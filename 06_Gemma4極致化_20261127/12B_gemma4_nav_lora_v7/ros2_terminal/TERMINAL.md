# 終端機地點抽取（ROS 2 topic）

用 ROS 2 topic 把 12B nav-LoRA 包成服務，在終端機輸入中文路線，立刻看到地點 + 完整效能表。

## 架構

```
終端機 nav_client ──/ornith/nav/request──▶ nav_node ──/completion──▶ llama-server:8080
              ◀──/ornith/nav/response──┘              (cache_prompt + stream)
```

為什麼走 `/completion` 而不是 `/v1/chat/completions`：
這個 LoRA 是 raw completion 模型，沒有 chat template。chat 端點會退化成一般助手
（實測回「幫你改寫句子」），0 shot EM = 0。node 自己注入「lite rules + 6 shots」前綴。

## 啟動

```bash
# 1. llama-server（8080）
bash ~/Desktop/LLM_faster/11_28/實驗12B/start-server-mtp.sh

# 2. ROS 2 node（背景常駐）
cd ~/Desktop/TensorRT_Edge_LLM_Test/ros2_ws
source /opt/ros/jazzy/setup.bash && source install/setup.bash
setsid nohup ros2 run ornith_nav_ros2 nav_node > /tmp/ornith-nav-node.log 2>&1 < /dev/null & disown
```

## 使用

```bash
cd ~/Desktop/TensorRT_Edge_LLM_Test/ros2_ws
source /opt/ros/jazzy/setup.bash && source install/setup.bash

# 單發
ros2 run ornith_nav_ros2 nav_client "從大廳往會議室走，途中經過櫃檯"

# 串流（逐 token 顯示）
ros2 run ornith_nav_ros2 nav_client --stream "從大廳往會議室走，途中經過櫃檯"

# 互動（Ctrl-D 離開）
ros2 run ornith_nav_ros2 nav_client
ros2 run ornith_nav_ros2 nav_client --stream     # 互動 + 串流

# 原始 JSON
ros2 run ornith_nav_ros2 nav_client --json "從大廳往會議室走"
```

## 串流輸出範例

```
大廳,櫃檯,會議室

┌──────────────────────────────────────────────┐
│ 地點    │ 大廳,櫃檯,會議室                     │
│ 原始    │ '大廳,櫃檯,會議室'                   │
│ TTFT    │     184 ms  首字                     │
│ E2E     │     618 ms  ███████████████████████· │
│ prefill │     194 ms  新算 4 / 總 179 token    │
│ decode  │     418 ms  10 token @ 21.52 t/s     │
│ KV 命中 │  175/179   98%                       │
│ MTP     │   8/10   接受率 80%                  │
└──────────────────────────────────────────────┘
```

串流模式只吐答案本身，沒有任何提示行（不回顯問題、不印首字延遲）。
表格在串流結束後才印，作為完整紀錄。

欄位說明：

| 欄位 | 意義 |
|---|---|
| 地點 | 抽取結果（逗號分隔；沒有地點顯示「（無）」） |
| 原始 | 模型未加工輸出 |
| TTFT | 首字延遲（送出 → 第一個 token） |
| E2E | 端到端（送出 → 最後一個 token） |
| prefill | prompt 評估時間；「新算」= 這次實際計算的 token 數 |
| decode | 生成時間、token 數、速度 |
| KV 命中 | 前綴快取沿用 / 總 token |
| MTP | draft 提案 / 接受數、接受率 |

E2E 那行的色條：青=prefill、綠=decode、灰=其他（佇列/傳輸）。

## 參數（node）

| 參數 | 預設 | 說明 |
|---|---|---|
| `server_url` | `http://127.0.0.1:8080` | llama-server |
| `max_tokens` | `192` | 長句（19 個地點 ≈ 82 token）也夠用 |
| `shots` | `6` | few-shot 數量（12B 6 = EM 0.9435、9B 6 = EM 1.0000） |
| `rules_mode` | `lite` | `lite` / `full` / `none` |
| `cache_prompt` | `True` | 前綴快取（E2E −52%） |
| `answer_prefix` | `gemma` | prompt 尾端接 `<|channel>thought\n<channel|>`，杜絕思考通道外洩 |

覆寫範例：

```bash
ros2 run ornith_nav_ros2 nav_node --ros-args -p shots:=4 -p rules_mode:=lite
```

## 效能（2026-11-30 實測）

| 指標 | 12B v7 | **Ornith 9B v6** |
|---|---:|---:|
| TTFT | 174–205 ms | **141–320 ms** |
| E2E | 589–856 ms | **559–937 ms** |
| KV 命中 | 89–99% | 91–98% |
| decode | 12.6–21.2 t/s | **11.7–26.9 t/s** |
| EM | 0.9435 | **1.0000** |

## 網路橋接（TCP 9000，導航用）

`nav_bridge` 把 ROS topic 包成 TCP：對方連進來、送一行文字、收一行地點。
選 TCP 的原因：導航指令不能掉、不能重複；TCP 由 kernel 重傳，
加上 `request_id` 冪等，重送不會重跑推論。

```bash
# 我們開 9000，對方連進來（目前用這個）
ros2 run ornith_nav_ros2 nav_bridge --listen 0.0.0.0:9000

# 加 --json：請求和回應都走 JSON
ros2 run ornith_nav_ros2 nav_bridge --listen 0.0.0.0:9000 --json
```

啟動時 log 會印出目前 IP（DHCP 會變）：

```
[bridge] TCP listening on 0.0.0.0:9000；本機 jetson 192.168.0.146:9000
```

協定：UTF-8、`\n` 分隔一行一筆。

| 方向 | 內容 |
|---|---|
| 請求 | 純文字，或 `{"query": "...", "request_id": "..."}` |
| 回應 | `places_text`（如 `大廳,櫃檯,會議室`；無地點 = `（無）`）+ `\n` |
| 回應（`--json`） | node 的完整 JSON（含 TTFT / E2E / cache_n / 錯誤） |
| 測試 | `PING` → `PONG` |

**冪等**：同一個 `request_id` 在 5 分鐘內重送（就算同時多條連線），
只會真的推論一次，其他直接回同一個答案。12B 兩次生成不保證一樣，
所以導航端一定要帶 id。

斷線由 bridge 的 TCP keepalive 與對方重連處理；對方重連後可以沿用同一個 id。

### UDP 備援（仍可用）

```bash
ros2 run ornith_nav_ros2 nav_bridge --udp --listen 0.0.0.0:9000
```

一則 datagram = 一筆，回應不含換行。datagram 建議 < 1200 bytes；
掉包請用同一個 `request_id` 重送（回 5 分鐘快取）。

## 長句與思考通道（2026-12-01 修正）

**症狀**：長 prompt（>約 200 token）會回 `<|channel>thought`，或被截成空答案。

**原因**：Gemma 4 會先吐 `<|channel>thought\n<channel|>`；`stop: ["\n"]` 剛好停在
思考通道的換行，答案還沒開始就結束了。

**修法**（`nav_node.py`）：
1. prompt 尾端直接接 `<|channel>thought\n<channel|>`（`answer_prefix=gemma`），
   模型從答案第一個字開始生成。
2. `ThinkFilter` 逐 chunk 過濾 `<|channel>…<channel|>` 與 ` thinking…</think>`，
   串流 topic 也不會漏出標記。
3. `max_tokens` 48 → 192。

**效果**：124 題 EM 0.9032 → **0.9435**（117/124），0 題殘留 marker；
19 個地點的長句可完整輸出（5.1 s，82 token @ 20.6 t/s）。

長句仍有模型本身的上限：實測 19 個指定停靠點會少 1 個重複經過的點
（18/19、順序正確），換 `rules=full` 或 `shots=4` 都一樣。

## 注意

- **一次只能有一個 nav_node**：兩個會搶同一個 topic，client 會收到舊 node 的回應
  （症狀：`prompt_tps: 0.0`、wall 比 E2E 多 ~700 ms）。
- 互動模式第一次 `wall` 會比 E2E 多 ~700 ms，是 ROS discovery 握手，第二次起正常。
- 冷啟動第一次 prefill 1116 ms（前綴快取尚未建立），之後 175 ms。
- 需要 llama-server 已在 8080（見 `start-server-mtp.sh`）。

## 檔案

| 檔案 | 用途 |
|---|---|
| `ornith_nav_ros2/nav_node.py` | topic 服務（/completion + cache + stream + chunk 串流 + 思考通道過濾） |
| `ornith_nav_ros2/nav_client.py` | 終端機 client（表格 + `--stream` 串流） |
| `ornith_nav_ros2/nav_bridge.py` | TCP ↔ ROS 橋接（外部接收端用） |
| `ornith_nav_ros2/prompts.py` | rules / shots / `ThinkFilter` / 解析 |
| `launch/ornith_nav.launch.py` | 一起啟動 node + GUI |