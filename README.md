# Jetson Orin NX 上的 LLM 推論加速實驗

本 repository 彙整在 **Jetson Orin NX 16GB** 上進行的 LLM 推論效能、導航任務與部署實驗，涵蓋 llama.cpp、TensorRT Edge-LLM、量化、MTP 投機解碼、KV 前綴快取、ROS 2 導航與 LIMO T35 車機介面。

> **資料更新至 2026-12-02。** 本 repo 以實驗報告、評估程式、測試資料與原始輸出為主；模型權重不納入。Gemma 4 12B Nav-LoRA v7 的 GGUF 是已合併 LoRA 的推論模型，LoRA 訓練權重與訓練流程並未存放在此 repo。
>
> **最新車機整合**：[LIMO T35 車機原始碼與實測](07_LIMO_T35_UI_20261202/README.md) 收錄網頁與 ROS 2 的端到端延遲、逐筆資料和部署流程。

## 專案速覽

| 目標 | 目前代表結果 | 實驗與報告 |
|---|---|---|
| 小模型高吞吐推論 | Gemma 4 E4B Q4_K_M + MTP：自然思考內容最高 **40.5 tok/s** | [E4B 模型實驗](01_Gemma4_E4B_Google/README.md)、[調參與比較](01_Gemma4_E4B_Google/) |
| 導航任務模型 | Gemma 4 12B Nav-LoRA v7：124 題 **EM 0.9435 / F1 0.9726** | [12B 實驗總結](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/總結_端到端與記憶體_20261201.md) |
| LoRA 導航基準 | Ornith 1.5 9B v6 Nav-LoRA：124 題 **EM/F1 1.0000**；30 題 holdout EM 0.9333 | [Ornith v6 部署與效能](04_Ornith-1.5-9B/ornith-v6-deploy-report.md)、[終端機實測](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/Ornith9B終端機實測.md) |
| 推論加速 | 12B 加 MTP 後 decode 約 **13.2 tok/s**；KV 前綴快取使同條件 E2E 中位數由 1,612 降至 **778 ms** | [MTP 報告](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/MTP投機解碼_12B.md)、[KV 快取與 runsheet](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/KV前綴快取_12B.md) |
| 導航服務整合 | ROS 2 node/client/bridge；TCP 9000 支援 request_id 冪等 | [長句與網路橋接](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/長句與網路橋接.md) |
| LIMO T35 車機 UI | 三層地圖與 ROS 2 規劃整合；兩站重新規劃網頁 E2E 平均 **774.8 ms** | [車機總覽與量測](07_LIMO_T35_UI_20261202/README.md)、[部署手冊](07_LIMO_T35_UI_20261202/README_T35.md) |

**重要：不同報告的數字來自不同 prompt、輸出長度、快取狀態與量測方式，不應直接橫向比較。** 以下各節標註測試條件；公平消融請參考 05 報告。

## 目錄

```text
.
├── 00_研究與目標文件/             加速技術研究、公開數據與目標分析
├── 01_Gemma4_E4B_Google/          Gemma 4 E4B：Edge-LLM、Q4_0、Q4_K_M + MTP
├── 02_Qwen3.5-9B_RedHat/          Qwen 3.5 9B Edge-LLM 對照實驗
├── 03_Qwen3.5-4B/                 Qwen 3.5 4B llama.cpp 對照實驗
├── 04_Ornith-1.5-9B/              Ornith v6 Nav-LoRA：llama.cpp、MTP 與 Edge-LLM 嘗試
├── 05_全模型消融實驗_20261126/    統一條件的跨模型/MTP 消融與測試資料
├── 06_Gemma4極致化_20261127/      E4B 推論極致化與 12B Nav-LoRA v7 實驗
│   ├── 報告/                      E4B 各階段、格式頻譜、kernel/硬體分析
│   └── 12B_gemma4_nav_lora_v7/    12B 部署、原始數據與 ROS 2 導航橋接
└── 07_LIMO_T35_UI_20261202/       T35 車機 UI、ROS 2 規劃整合、延遲與測試
```

詳細檔案清單可直接瀏覽各目錄；資料夾內 README 與報告記錄了各方法、原始數據及限制。

## Gemma 4 12B Nav-LoRA v7

這組實驗將 **Gemma 4 12B Nav-LoRA v7 Q4_K_M** 部署在 Orin NX，評估導航地點抽取、解碼加速、快取、長輸入處理與外部服務橋接。主模型是使用者提供的已合併 LoRA GGUF（約 7.366 GB），不包含於 repository；MTP draft head 需另行取得。

### 主要結果

| 配置 / 條件 | 導航 EM / F1 | E2E 中位數 | Decode | 備註 |
|---|---:|---:|---:|---|
| 無 MTP，124 題 | 0.9032 / 0.9366 | 2,420 ms | 5.8–6.2 tok/s | 6-shot 基線 |
| + MTP，124 題 | 0.9032 / 0.9366 | 1,688 ms | 13.2 tok/s | `n_max=5`；decode 約 2.13× |
| + MTP + KV 前綴快取，配對 124 題 | 0.9032 / 0.9366 | 778 ms | 13.88 tok/s | 同一 session 配對，逐題輸出相同 |
| 最終 prompt 修正，124 題 | **0.9435 / 0.9726** | **769 ms** | 14.28 tok/s | 關閉思考通道前綴；marker 殘留 0 題 |
| 本機互動短句 | — | 594–790 ms | 17–21 tok/s | 單次短查詢，非 124 題中位數 |
| 19 點長句 | — | 2,699 ms¹ | — | TCP 橋接實測；完整長句報告另列不同測次結果 |

¹ 19 點長句不同測次約 2.7–5.1 秒，輸出有時會漏掉一個重複停靠點；請以各次報告記錄的輸入、快取與量測方式為準。

### 關鍵實驗發現

- **MTP 投機解碼：** 由約 6.2 提升至 13.2 tok/s；在相同 124 題導航測試中，EM/F1 不變，E2E 中位數由 2,420 降至 1,688 ms。12B 主模型不含 draft tensor，需額外載入 Gemma 4 12B MTP head。
- **KV 前綴快取：** 對重複的固定 prompt 前綴，prefill 中位數由約 1,116 降至 175 ms，E2E 由 1,612 降至 778 ms；逐題輸出一致。冷啟動或前綴不同時不會得到同樣收益。
- **LoRA 導航表現：** 6-shot 與規則文字對模型進入地點抽取模式很重要；0-shot 測試失敗。最新版以關閉 Gemma 思考通道的 answer prefix、串流 ThinkFilter 和較高輸出上限，將 EM 從 0.9032 提升至 0.9435。
- **部署限制：** Orin NX 使用 UMA，CPU/GPU 共用 16GB 記憶體。12B + MTP 的 llama-server RSS 約 9.5 GiB；`--spec-draft-n-ubatch 64` 對此配置不可省，否則可能發生 NvMap OOM。
- **介面限制：** 這個 raw completion LoRA 模型需走 `/completion`；報告記錄 `/v1/chat/completions` 會套用不相容的 chat template。
- **橋接：** ROS 2 `nav_bridge` 使用 TCP 9000、以換行分隔訊息；重送同一 `request_id` 可避免重複推論。導覽服務檔案在 `ros2_terminal/`。

### 12B 主要報告

- [12B 端到端、記憶體與整合總結（2026-12-01）](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/總結_端到端與記憶體_20261201.md)
- [12B 部署與 124 題基線](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/12B部署與實測.md)
- [MTP 投機解碼測試](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/MTP投機解碼_12B.md)
- [KV 前綴快取測試](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/KV前綴快取_12B.md)
- [長句、思考通道與 TCP 橋接](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/長句與網路橋接.md)
- [完整原始數據 runsheet](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/raw12/runsheet.md)

## Ornith 1.5 9B v6 Nav-LoRA

Ornith v6 是本 repo 收錄的導航任務微調模型之一；模型為 `ornith-9b-v6-Q4_K_M.gguf`（約 5.43 GB），部署在 Orin NX 的 llama.cpp SM87 build。此版本的 MTP tensor（`blk.32.nextn.*`）**已包含在主模型內**，不需要另外準備 `-md` draft GGUF。repository 收錄部署/效能報告、導航評估結果和跨模型消融；模型權重本身不納入。

### 導航正確率與快取測試

124 題 cache ON/OFF 是配對測試；兩組的逐題答案相同，並且均為 EM/F1 1.0000。快取影響 prefill/E2E，decode 吞吐基本不變。

| 指標 | Prefix cache OFF | Prefix cache ON |
|---|---:|---:|
| 導航 test set | 124 題：EM/F1 **1.0000 / 1.0000** | 124 題：EM/F1 **1.0000 / 1.0000** |
| E2E 中位數 | 1,282 ms | **886 ms**（約快 31%） |
| Prefill | 866 ms | **284 ms** |
| Decode | 16.88 tok/s | 16.77 tok/s |
| 100 次連續請求 p95 | 1,341 ms | **584 ms** |
| 輸出穩定性 | 100 次輸出一致 | 100 次輸出一致 |

另在 `nav_holdout_v1` 30 題測得 **EM 0.9333 / Set-F1 0.9867**；已知兩題錯誤涉及干擾地名。部署與 5 題終端機試跑的詳細設定、TTFT、MTP 接受率及記憶體資料以各報告為準。

### MTP 與公平消融

- **實際導航輸出（124 題、cache ON）：** MTP 內嵌在模型中；記錄的 decode 約 **16.77 tok/s**，MTP 接受率約 **0.80**。不需另加 draft 模型檔。
- **固定 64 token 公平 decode 測試（05）：** Ornith v6 從無 MTP **9.9** 提升至有 MTP **18.9 tok/s（+91%）**；test/holdout EM 為 **1.000 / 0.933**，不受 MTP 開關影響。此固定長度測試和實際 7–11 token 導航輸出的 decode 數字不是同一量測條件。
- **資源代價（05 統一消融配置）：** MTP off/on 的 RAM 約 **10.4 / 12.3 GB**；VDD_IN 電軌約 7.8 / 8.0 W。功耗數字是電軌讀值，非整板功耗。
- **適用情境：** 這個 nav-LoRA 在所測導航資料上正確率高、模型檔較 12B 小；較長 prefill 仍是 E2E 的主要成本。此結果不能直接推論到一般聊天或未測任務。

### Ornith v6 相關資料

- [Ornith v6 模型方法與實驗索引](04_Ornith-1.5-9B/README.md)
- [Ornith v6 部署與效能報告](04_Ornith-1.5-9B/ornith-v6-deploy-report.md)
- [Ornith v6 記憶體分析](04_Ornith-1.5-9B/ornith-v6-memory-analysis.md)
- [與 Gemma 12B 配對的終端機與 124 題實測](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/Ornith9B終端機實測.md)
- [全模型公平消融](05_全模型消融實驗_20261126/全模型消融實驗報告.md)

> **比較注意：** 05 的跨模型表中 Ornith v6 經 LoRA 微調，而 Gemma 4 E4B/Qwen 3.5 4B 是未微調模型。該表的準確率差異同時包含訓練狀態差異，不能解讀成單純架構優劣。

## Gemma 4 E4B 與跨模型比較

### Gemma 4 E4B

E4B 的主要部署比較如下。這些數據是各方法原始報告結果，prompt、輸出與 cache 條件不完全相同：

| 推論方式 | Decode | TTFT | Prefill | RAM | 摘要 |
|---|---:|---:|---:|---:|---|
| llama.cpp Q4_K_M + MTP | 37.7；調參後最高 40.5 tok/s | 252 ms | 857 tok/s (pp512) | 10.7 GB | 自然思考內容；MTP 接受率會隨輸出型態改變 |
| llama.cpp Q4_0 | 15.3 tok/s | 237 ms | 979 tok/s (pp512) | 8.7 GB | 記憶體較省 |
| TensorRT Edge-LLM INT4 | 15.8 tok/s | 154 ms | 659 tok/s | 15.1 GB | TTFT 較低，但記憶體餘裕很小 |

- 40.5 tok/s 是自然思考內容的調參結果；05 的公平測試以任意內容固定生成 64 token，Gemma 4 E4B + MTP 為 18.2 tok/s。兩者不能視為同條件基準。
- [E4B 方法與數據說明](01_Gemma4_E4B_Google/README.md)
- [E4B 極致化總結](06_Gemma4極致化_20261127/報告/總結.md)

### 公平消融與其他模型

[05 全模型消融報告](05_全模型消融實驗_20261126/全模型消融實驗報告.md) 整理 Gemma 4 E4B、Ornith v6、Qwen 3.5 4B 等配置的 MTP on/off、固定長度 decode、功耗與導航 E2E 測試。其他模型和方法詳見：

- [Qwen 3.5 9B](02_Qwen3.5-9B_RedHat/README.md)（早期對照）
- [Qwen 3.5 4B](03_Qwen3.5-4B/README.md)（早期對照）
- [Ornith 1.5 9B](04_Ornith-1.5-9B/README.md)（包含 v6 LoRA 部署與 MTP）
- [研究與目標文件](00_研究與目標文件/)

## LIMO T35 車機 UI 與 ROS 2 整合

[07 專案目錄](07_LIMO_T35_UI_20261202/) 新增可在 T35/Ubuntu 22.04 上執行的車機示範介面、本機 Python HTTP 服務、ROS 2 規劃接點、測試與逐筆延遲資料。網頁以 HTML/CSS/JavaScript、SVG 和 Three.js 建置；地圖涵蓋 B1、1F、2F，共 33 個示範地點，路徑依走廊圖用 Dijkstra 計算。

### 車機端延遲

以下數值取自 T35 上的 Chrome 實測。網頁 E2E 包含本機 HTTP 呼叫及收到、解析完整回覆；ROS 2 往返包含發布請求、對端規劃與收到完整回覆。每個重新規劃場景使用新請求，結果均在使用者確認導航前取得。

| 場景 | 樣本數 | 網頁 E2E | ROS 2 往返 | 結果 |
|---|---:|---:|---:|---|
| 兩站重新規劃 | 3 | 平均 **774.8 ms**（751.5–803.7） | 平均 767.7 ms | 3/3 順序正確 |
| 三層各兩站（六站） | 3 | 平均 **3,228.2 ms**（3,039.8–3,558.8） | 平均 3,221.2 ms | 3/3 六站順序正確 |
| 跨樓層、折返並取消一站 | 1 | 2,158.0 ms | 2,152.3 ms | 5 站正確；取消的 1F 檢驗中心未納入 |
| 相同句子重新請求 | 1 | 712.9 ms | 705.9 ms | 取得對端 request_id |
| 相同句子沿用本機回覆 | 1 | **5.6 ms** | 未送出 | 沿用原 request_id，沒有再次呼叫對端 |

CSV 另有兩筆 Python HTTP API 交叉驗證（681.61 ms 新請求、1.33 ms 沿用）；未納入 Chrome 統計。重複請求的低延遲來自車機本機快取，不代表對端模型推論速度。這批測試沒有控制對端 prompt cache 狀態，因此作為整合延遲觀察，不作模型效能基準。

### 架構與目前限制

- T35 的文字規劃主要透過 ROS 2 Humble 的 `/ornith/nav/request` 與 `/ornith/nav/response` topics，訊息型別為 `std_msgs/msg/String`。前端取得地點順序後，使用者確認才進入本機路線示範。
- 車機對相同文字可沿用本機記憶體中的成功回覆與原 `request_id`；快取最多保留 32 筆，服務重啟後清空。跨系統測試另驗證了 TCP 9000 換行分隔請求與舊 UDP 模式，但這不是車機目前的主要規劃通訊路徑。
- 車輛位置、電梯、電量、感測器、行駛動畫與急停目前是**模擬**；急停只停止示範動畫，不是實車硬體急停。實車啟動、急停與進度回報尚待接線驗收。
- Android Auto 使用 Google DHU 2.x 原生視窗；目前驗證過瀏覽器與替身接收端流程，實機手機投影、觸控、音訊和拔線重連尚待驗收。CarPlay 目前是說明頁，不包含接收端或 Apple 認證。

### 車機部署與測試

在 T35/Ubuntu 22.04 上，先進入解壓後的專案目錄，再執行：

```bash
source /opt/ros/humble/setup.bash
bash start.sh
```

網址為 `http://127.0.0.1:8765/`。需執行測試時可使用：

```bash
bash start.sh --check
sha256sum -c SHA256SUMS
node --test tests/navigation.test.mjs
ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=87 python3 -B -m unittest discover -s tests -v
```

完整操作、Android Auto DHU 設定與驗收事項見 [LIMO T35 部署手冊](07_LIMO_T35_UI_20261202/README_T35.md)。逐筆資料、測試句與檔案校驗表：[`latency.csv`](07_LIMO_T35_UI_20261202/data/latency.csv)、[`cases.json`](07_LIMO_T35_UI_20261202/data/cases.json)、[`SHA256SUMS`](07_LIMO_T35_UI_20261202/SHA256SUMS)。

## 環境與重現

LLM 推論主要環境記錄為 Jetson Orin NX 16GB、MAXN_SUPER、CUDA 13.2、llama.cpp SM87 build；各報告標示了當次 JetPack/L4T、commit、參數與測試條件。車機介面另以 Ubuntu 22.04、Python 3.10 和 ROS 2 Humble 部署。請以實驗機上的模型檔路徑替換下列檔名，並依照對應報告取得正確 MTP draft：

```bash
# E4B + MTP：從 repository 根目錄執行
bash 01_Gemma4_E4B_Google/方法C_llama.cpp_Q4KM_MTP/run-gemma4-mtp.sh

# 12B Nav-LoRA v7 + MTP：代表性參數；需要另行準備兩個 GGUF
llama-server -m gemma-4-12b-nav-lora-v7-Q4_K_M.gguf \
  -md mtp-gemma-4-12B-it-Q4_0.gguf \
  --spec-type draft-mtp --spec-draft-n-max 5 --spec-draft-n-ubatch 64 \
  -ngl 99 -fa on -c 2048 -b 1024 -ub 256 -t 4 \
  -ctk q8_0 -ctv q8_0 -np 1 --swa-full --reasoning off
```

測試資料、Python 評估程式、逐題 JSONL 和原始 server log 分別存於 05、06 與 07 子目錄。這些命令是對應實驗環境的參考，不代表在一般桌機或不同 llama.cpp build 上可直接重現相同效能。
