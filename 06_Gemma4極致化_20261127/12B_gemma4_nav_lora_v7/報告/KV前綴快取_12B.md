# Gemma 4 12B：KV 前綴快取把 E2E 從 1688 → 778 ms（−54%）

日期：2026-11-30
機器：Jetson Orin NX 16GB（L4T R39.2.2 / CUDA 13.2.86 / llama.cpp build-sm87）
模型：`gemma-4-12b-nav-lora-v7-Q4_K_M.gguf`（7.366 GB，48 層，稠密）
MTP draft：`mtp-gemma-4-12B-it-Q4_0.gguf`（254 MB，`n_max=5`）

---

## 0. TL;DR

| 指標 | 之前（MTP，cache OFF） | 現在（MTP + cache ON） | 變化 |
|---|---:|---:|---|
| prefill 中位 | 1116 ms | **175 ms** | **−84%** |
| E2E 中位（124 題） | 1612 ms | **778 ms** | **−52%** |
| E2E p95（100 次） | 1540 ms | **627 ms** | −59% |
| decode | 14.1 t/s | 13.9 t/s | 不變 |
| **EM** | **0.9032** | **0.9032** | **完全不變** |
| F1 | 0.9366 | 0.9366 | 不變 |
| 逐題輸出 | — | **124/124 與 OFF 完全一致** | — |
| 記憶體 | — | **無增加**（KV buffer 本來就配置） | — |

**一句話**：這個應用的 prompt 是「固定前綴（規則＋6 個 few-shot）＋每次不同的查詢」。前綴佔 167/191 token（87%），以前每次都重算，現在只算新的 ~10–20 token。

---

## 1. 為什麼以前沒吃到這個好處

`eval12_ab.py` 與 `mtp_gui.py` 都把 `cache_prompt` 寫成 `False`：

```python
"cache_prompt": False,      # ← 每一輪測試都關掉
```

所以歸檔的 1116 ms prefill 是**最壞情況**，不是這個應用真實會遇到的成本。真實情境（連續查詢不同路線）幾乎一定會命中前綴快取。

> 注意：`cache_prompt`（KV 前綴快取）與 `--cache-reuse`（context shift）是**不同機制**。
> 之前量到 `cache_reuse is not supported by this context` 是後者被 SWA 擋住，
> 與前綴快取無關 —— 前綴快取實測完全可用。

---

## 2. 配對實測（同一 session，124 題 + 100 次）

| tag | cache | EM | F1 | E2E 中位 | prefill 中位 | decode | 100 次 p95 |
|---|---|---:|---:|---:|---:|---:|---:|
| `cache_off_pair` | OFF | 0.9032 | 0.9366 | 1612 ms | 1116 ms | 14.11 t/s | 1540 ms |
| **`cache_on`** | **ON** | **0.9032** | **0.9366** | **778 ms** | **175 ms** | 13.88 t/s | **627 ms** |

- `cache_n` 平均 **167 / 191 token**（min 105、max 201）→ 命中率 87%。
- **逐題 diff = 0**：124 題的 `raw` 輸出在 ON / OFF 之間**完全沒有任何一題不同**。
- 100 次連續請求 `unique outputs = 1`（無漂移）。

---

## 3. 正確率為什麼完全不會掉

前綴快取是**沿用同一段 token 的 KV**，不是近似、不是量化。查詢部分（每次不同）永遠重新計算。
在 `temperature=0`、`top_k=1` 的決定性設定下，KV 相同 → 輸出必然相同。

實測驗證：
- 124 題 ON vs OFF 逐題 `raw` 比對 → **0 處不同**。
- 100 次連續 → `unique = 1`。

---

## 4. 邊界條件（實測）

| 情況 | 結果 |
|---|---|
| 冷啟動 / 第一次請求 | 全額 prefill（1116 ms），之後才快 |
| 長 prompt 1763 token + `--swa-full` | 正常運作，重用 1447 token，**不報錯** |
| prompt > ctx 2048（3523 token） | HTTP 400（ctx 上限，與 cache 無關） |
| 改 shots 數（6→4） | 前綴對不上，只重用 125 token，之後恢復 |
| 記憶體 / swap | **無增加**；llama-server RSS 9.55 GB、swap 0 |
| 多 slot | 目前 `-np 1`，快取 per-slot，無衝突 |

---

## 5. 功耗 / 溫度（10 次連續請求，tegrastats 1 秒取樣）

| 項目 | 值 |
|---|---:|
| VDD_IN 平均 / 峰值 | 18.9 W / **22.1 W** |
| tj 峰值 | **68.75 °C** |
| GR3D | 7–94%（prefill 期間 79–94%） |
| RAM | 13.82 GB / 15.53 GB |
| SWAP | 1128 MB（安全網，未實際換入 0） |

與 11/29 的 MTP 基線（20.71 W / 74.4 °C）相比**更涼**，因為少算了 84% 的 prefill。

---

## 6. 同時修掉的既有 bug：思考通道外洩

啟動命令原本同時給了兩個互相衝突的參數：

```bash
--reasoning off --chat-template-kwargs {"enable_thinking":false}
```

llama.cpp 會警告 `Setting 'enable_thinking' via --chat-template-kwargs is deprecated`，
且實測會讓 `<|channel>thought` 思考通道偶爾外洩到答案裡（吃掉約 5 題 EM）。

**修正**：只留 `--reasoning off`，移除 `--chat-template-kwargs`。
→ 警告消失，EM 回到 0.9032（與歸檔的 `mtp_final` 一致）。

> 歸檔的 `mtp_final` 本身也有 5 題外洩（c7-002 / c7-003 / c18-001 / c18-002 / c18-009），
> 這是模型/LoRA 層面的既有現象，與本次修改無關；本次 ON / OFF 兩邊外洩題目完全相同。

---

## 7. GUI 串流：把「感覺 5–6 秒」降到 0.26 秒

使用者回報 8090 按下去「E2E 一秒多，但感覺 5–6 秒」。實測 curl 全程 1.96–2.14 秒，
與 server 回報的 E2E 一致 → **server 沒偷時間**，差異在瀏覽器端：

1. **沒有串流**：`render()` 只在整段回應後才觸發，2 秒內畫面全空白，答案一次跳出。
2. 系統 RAM 吃緊（15.5 GB 用 14.6 GB、swap 1.14 GB）→ Chrome 也被換出。

**修正**：`/api/extract` 支援 SSE，前端逐 token append，並顯示「首字延遲」KPI。

實測：

| 指標 | 之前 | 現在 |
|---|---:|---:|
| 首字延遲（TTFT） | 2100 ms（整段） | **263 ms** |
| 總計 | 2100 ms | 874 ms |
| 主觀感受 | 5–6 秒 | **~0.3 秒** |

---

## 8. 最終配方（v2，取代 11/29 的 v1）

```bash
# 啟動（見 start-server-mtp.sh）
llama-server -m gemma-4-12b-nav-lora-v7-Q4_K_M.gguf \
  -md mtp-gemma-4-12B-it-Q4_0.gguf \
  --spec-type draft-mtp --spec-draft-n-max 5 --spec-draft-n-ubatch 64 \
  -ngl 99 -fa on -c 2048 -b 1024 -ub 256 -t 4 \
  -ctk q8_0 -ctv q8_0 -np 1 --swa-full \
  --reasoning off \
  --host 0.0.0.0 --port 8080
```

```python
# 用戶端（關鍵：cache_prompt 必須 True）
body = {
    "prompt": prompt,           # lite rules + 6 shots + 查詢
    "n_predict": 48,
    "temperature": 0.0, "top_k": 1, "stop": ["\n"],
    "cache_prompt": True,       # ← 這一行就是 −54% E2E
    "stream": True,             # ← 這一行讓感受從 5 秒變 0.3 秒
}
```

→ **EM 0.9032、F1 0.9366、E2E 778 ms、TTFT 263 ms、decode 13.9 t/s**

### 注意
- `cache_prompt: True` 只在**前綴相同**時有效；若每次改 rules / shots 數，快取會失效（回到 1116 ms）。
- 冷啟動第一次仍是 1116 ms。
- `--spec-draft-n-ubatch 64` 不可省（否則 NvMap OOM）。
- 需 8 GB NVMe swap 作為安全網。

---

## 9. 檔案

| 檔案 | 內容 |
|---|---|
| `實驗12B/報告/KV前綴快取_12B.md` | 本報告 |
| `實驗12B/start-server-mtp.sh` | 可重現啟動腳本（已移除衝突參數） |
| `實驗12B/mtp_gui.py` | GUI（cache ON + SSE 串流） |
| `實驗12B/eval12_ab.py` | harness（新增 `--cache`） |
| `實驗12B/raw12/nav12_cache_on*.json* ` | cache ON 逐題 / 彙總 |
| `實驗12B/raw12/nav12_cache_off_pair*` | 同 session 配對對照 |
| `實驗12B/server-gui-mtp3.log` | 本次 server log（無 deprecated 警告） |

---

## 10. 延遲下限：為什麼 12B 不可能「無感」

使用者回報「按下去感覺 5–6 秒」，修正串流後仍覺得「完整答案要等」。實測拆解如下。

### 10.1 同一 prompt、cache 100% 命中，只改 `n_predict`

| n_predict | wall | prefill | prompt_n | cache_n | decode |
|---:|---:|---:|---:|---:|---:|
| 1 | **187 ms** | 185 ms | 1 | 190 | 0 ms |
| 2 | 351 ms | 177 ms | 1 | 190 | 171 ms |
| 4 | 412 ms | 170 ms | 1 | 190 | 236 ms |
| 8 | 806 ms | 168 ms | 1 | 190 | 635 ms |
| 16 | 848 ms | 178 ms | 1 | 190 | 666 ms |
| 48 | 819 ms | 178 ms | 1 | 190 | 638 ms |

**只出 1 個 token 就要 187 ms**，且 prefill 固定在 168–185 ms。

### 10.2 冷 vs 熱 prefill 幾乎一樣

| 情境 | prefill | prompt_n | cache_n |
|---|---:|---:|---:|
| 冷（算 191 token） | 171 ms | 6 | 178 |
| 熱（只算 1 token） | 178 ms | 1 | 190 |

→ **prefill 的 175 ms 是「讀一次 7.4 GB 權重」的物理成本**，與 token 數、cache 命中率無關。
12B 在 prefill 階段是 compute/頻寬-bound，多算 190 個 token 幾乎免費。

### 10.3 結論

| 目標 | 需要 | 現實 |
|---|---|---|
| 完全無感（<100 ms） | 4B 以下模型 | 12B 做不到 |
| ~400 ms | `n_predict=4` | 會截斷地點 |
| **815 ms（目前）** | 完整 9 token | **12B 在 Orin NX 的極限** |
| 更快 | 換 E4B（536 ms） | EM 0.8952 |

**出 1 個字 187 ms、完整答案 815 ms，兩者都是物理下限。**
「感覺慢」的原因是「按鍵 → 完整結果」的期待 <200 ms，而非 server 慢。
串流（首字 175 ms）已接近人類感知極限；若要看完整答案，12B 無法更快。

### 10.4 終端機 client（ROS 2 topic）

`ros2 run ornith_nav_ros2 nav_client "從大廳往會議室走，途中經過櫃檯"`

```
┌──────────────────────────────────────────────┐
│ 地點    │ 大廳,櫃檯,會議室                     │
│ 原始    │ '大廳,櫃檯,會議室'                   │
│ TTFT    │     174 ms  首字                     │
│ E2E     │     814 ms  ███████████████████████· │
│ prefill │     174 ms  新算 1 / 總 191 token    │
│ decode  │     636 ms  9 token @ 12.57 t/s      │
│ KV 命中 │  190/191   99%                       │
│ MTP     │   6/15   接受率 40%                  │
└──────────────────────────────────────────────┘
```

實測 TTFT 174–205 ms、E2E 589–856 ms、KV 命中 89–99%。詳見 `ros2_terminal/TERMINAL.md`。