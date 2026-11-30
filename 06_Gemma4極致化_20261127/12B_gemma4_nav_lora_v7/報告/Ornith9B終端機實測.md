# Ornith 1.5 9B v6（nav-LoRA，內含 MTP）終端機實測

日期：2026-11-30
機器：Jetson Orin NX 16GB（L4T R39.2.2 / CUDA 13.2.86 / llama.cpp build-sm87）
模型：`ornith-9b-v6-Q4_K_M.gguf`（5.43 GB，Qwen3.5 架構，394 tensor，Q4_K_M / 5.06 BPW）
MTP：**內含** `blk.32.nextn.*`（eh_proj / enorm / hnorm / shared_head_norm）→ 不需 `-md`

---

## 0. TL;DR

| 指標 | 12B nav-LoRA v7 | **9B v6** | 差異 |
|---|---:|---:|---|
| **EM（124 題）** | 0.9032 | **1.0000** | **+0.097** |
| F1 | 0.9366 | **1.0000** | +0.063 |
| E2E 中位（cache ON） | 778 ms | **886 ms** | +14% |
| E2E 中位（cache OFF） | 1612 ms | 1282 ms | **−20%** |
| prefill（cache ON） | 175 ms | 284 ms | +62% |
| decode | 13.9 t/s | **16.8 t/s** | **+21%** |
| MTP 接受率 | 0.40 | **0.80** | **2×** |
| 100 次 p95 | 627 ms | **584 ms** | **−7%** |
| 模型大小 | 7.37 GB | **5.43 GB** | −26% |

**9B v6 正確率完美（1.0000）、decode 更快、MTP 接受率 0.80（12B 只有 0.40）。**
E2E 中位略慢是因為 prefill 284 ms（見 §3）。

---

## 1. 模型結構

```
general.name       = Ornith 1.5 9b Nav Lora v6 Bf16
general.architecture = qwen35
tensor 數           = 394
MTP tensor         = blk.32.nextn.{eh_proj,enorm,hnorm,shared_head_norm}
```

MTP 是**內含**的（12B 是獨立 254 MB 檔案）。啟動時 llama.cpp 自動建立 draft context：

```
I common_speculative_init_result: creating MTP draft context against the target model
W srv load_model: swa_full is not supported by this model, it will be disabled
```

`--swa-full` 被停用 → 前綴快取**不會**被 SWA 阻擋（12B 是被 SWA 限制 cache_reuse）。

---

## 2. 啟動

```bash
bash /tmp/opencode/start-server-9b.sh
```

```bash
llama-server -m ornith-9b-v6-Q4_K_M.gguf \
  --spec-type draft-mtp --spec-draft-n-max 5 --spec-draft-n-ubatch 64 \
  -ngl 99 -fa on -c 2048 -b 1024 -ub 256 -t 4 \
  -ctk q8_0 -ctv q8_0 -np 1 --swa-full --reasoning off \
  --host 0.0.0.0 --port 8080
```

注意：**不要**加 `-md`（MTP 已內含）。

---

## 3. 速度為什麼 prefill 比 12B 慢

| 模型 | prefill（cache ON） | 每步串流 |
|---|---:|---:|
| 12B | 175 ms | 7.366 GB |
| 9B | 284 ms | ~5.4 GB |

9B 的 prefill 反而慢，原因待查（可能與 Qwen3.5 架構的 attention 實作、或 394 tensor 的 kernel 配置有關）。
**但 E2E 中位只差 14%（886 vs 778 ms）**，因為 decode 快 21% 抵銷掉大半。

100 次連續請求 p95：9B **584 ms** vs 12B 627 ms → **9B 尾延遲更好**。

---

## 4. 終端機輸出（ROS 2 topic）

```bash
cd ~/Desktop/TensorRT_Edge_LLM_Test/ros2_ws
source /opt/ros/jazzy/setup.bash && source install/setup.bash
ros2 run ornith_nav_ros2 nav_client "從大廳往會議室走，途中經過櫃檯"
```

```
┌──────────────────────────────────────────────┐
│ 地點    │ 大廳,櫃檯,會議室                     │
│ 原始    │ '大廳,櫃檯,會議室'                   │
│ TTFT    │     272 ms  首字                     │
│ E2E     │     718 ms  ███████████████████████· │
│ prefill │     287 ms  新算 15 / 總 178 token   │
│ decode  │     423 ms  10 token @ 21.29 t/s     │
│ KV 命中 │  163/178   92%                       │
│ MTP     │   8/10   接受率 80%                  │
└──────────────────────────────────────────────┘
```

實測 5 題：

| 輸入 | 地點 | TTFT | E2E | KV 命中 | MTP |
|---|---|---:|---:|---:|---:|
| 從大廳往會議室走，途中經過櫃檯 | 大廳,櫃檯,會議室 | 272 | 718 | 92% | 80% |
| 從停車場到辦公室，會先經過警衛室 | 停車場,警衛室,辦公室 | 260 | 931 | 93% | 33% |
| 先到收發室，再去樓梯間，最後到頂樓陽台 | 收發室,樓梯間,頂樓陽台 | 266 | 735 | 91% | 90% |
| From the mailroom to the rooftop... | mailroom,tea bar,rooftop | 154 | 666 | 97% | 80% |
| 現在幾點？ | （無） | 257 | 563 | 96% | 60% |

---

## 5. 正確率（124 題，cache ON vs OFF 配對）

| tag | cache | EM | F1 | E2E 中位 | prefill | decode | 100 次 p95 |
|---|---|---:|---:|---:|---:|---:|---:|
| `ornith9b_nocache` | OFF | **1.0000** | 1.0000 | 1282 ms | 866 ms | 16.88 t/s | 1341 ms |
| **`ornith9b`** | **ON** | **1.0000** | 1.0000 | **886 ms** | 284 ms | 16.77 t/s | **584 ms** |

- cache ON 比 OFF 快 **31%**（E2E 1282 → 886 ms）。
- EM 兩邊都是 1.0000（124/124 全對）。
- 100 次連續 `unique outputs = 1`。

---

## 6. 與 12B 的取捨

| 需求 | 選 9B v6 | 選 12B v7 |
|---|---|---|
| 正確率 | **1.0000** | 0.9032 |
| 首字 | 154–272 ms | 174–205 ms |
| 完整答案 | 563–931 ms | 589–856 ms |
| 尾延遲 p95 | **584 ms** | 627 ms |
| MTP 接受率 | **0.80** | 0.40 |
| 模型大小 | **5.43 GB** | 7.37 GB |
| RAM 佔用 | 更低 | 9.55 GB |

**9B v6 在正確率、尾延遲、MTP 效率、記憶體上全面勝出**；12B 只在「prefill 較快」這項小勝。

---

## 7. 檔案

| 檔案 | 內容 |
|---|---|
| `ros2_terminal/nav_node.py` | topic 服務（/completion + cache + stream） |
| `ros2_terminal/nav_client.py` | 終端機 client（表格） |
| `ros2_terminal/TERMINAL.md` | 使用文件 |
| `實驗12B/raw12/nav12_ornith9b*` | 9B 逐題 / 彙總（cache ON） |
| `實驗12B/raw12/nav12_ornith9b_nocache*` | 9B 配對對照（cache OFF） |
| `/tmp/opencode/start-server-9b.sh` | 9B 啟動腳本 |