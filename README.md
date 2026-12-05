# Jetson Orin NX LLM 與 LIMO T35 實驗歸檔

本 repository 分為兩條主線：**Jetson Orin NX 上的 LLM 導航模型/推論實驗**，以及 **LIMO T35 車機 UI、ROS 2 整合與操作流程驗證**。本文是總索引；逐題輸出、完整參數、安裝步驟與測試原始資料放在各專項目錄。

> **資料更新至 2026-12-05。** 模型權重、T35 上的 ASR 匯出模型、DHU 執行檔、測試錄音和虛擬環境不納入 repository。LoRA GGUF 是推論模型；訓練權重與訓練流程不在此 repo。

## Repository 導覽

| 目錄 | 主題 | 主要入口 |
|---|---|---|
| `00_研究與目標文件/` | LLM 推論技術研究與挑戰目標 | [研究資料](00_研究與目標文件/) |
| `01_Gemma4_E4B_Google/` | Gemma 4 E4B：Edge-LLM、llama.cpp 量化與 MTP | [E4B README](01_Gemma4_E4B_Google/README.md) |
| `02_Qwen3.5-9B_RedHat/`、`03_Qwen3.5-4B/` | Qwen 模型早期對照實驗 | [Qwen 9B](02_Qwen3.5-9B_RedHat/README.md)、[Qwen 4B](03_Qwen3.5-4B/README.md) |
| `04_Ornith-1.5-9B/` | Ornith v6 Nav-LoRA、MTP 與部署比較 | [Ornith README](04_Ornith-1.5-9B/README.md) |
| `05_全模型消融實驗_20261126/` | 跨模型共通 protocol 與原始評估 | [公平消融報告](05_全模型消融實驗_20261126/全模型消融實驗報告.md) |
| `06_Gemma4極致化_20261127/` | E4B 極致化、Gemma 4 12B Nav-LoRA v7 及整合 | [12B 結果總結](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/總結_端到端與記憶體_20261201.md) |
| `07-11_LIMO_T35_Archive_20261204/` | T35 07–11 五個日期快照集中歸檔 | [歸檔總覽與版本選擇](07-11_LIMO_T35_Archive_20261204/README.md) |
| `12_LIMO_T35_KWS_Voice_20261205/` | 小蔣 KWS、語音地點確認、CPU/ASR 調度與原始測試快照 | [12 最新完整快照](12_LIMO_T35_KWS_Voice_20261205/README.md) |

## LIMO T35 最新版（2026-12-05）

目前新增「小蔣」喚醒、語音輸入、朗讀規劃順序與明確肯否確認，詳見 [12 號歸檔與 7 張操作快照](12_LIMO_T35_KWS_Voice_20261205/README.md)。含新機部署、底層調度、聲學漏偵測、NX 實測及 AOP 硬體邊界；真人完整流程仍待現場校準。

## LIMO T35 07–11 UI 執行快照

GitHub 已保存 07–11 各版 UI 程式與技術文件；本次補上各版本 Chromium 執行畫面，集中於 [07–11 歸檔目錄](07-11_LIMO_T35_Archive_20261204/README.md)。另有導航、語音流程、動態重規劃、電梯估時、車機整合及響應式 UI 的操作快照和測試界線，詳見歸檔中的 [功能快照紀錄](07-11_LIMO_T35_Archive_20261204/FEATURE_SNAPSHOTS.md)。快照包含桌面與手機尺寸，皆為模擬 UI，不是實車照片。

## 比較原則

- 下方的**跨模型主表**只呈現 05 中使用同一硬體、llama.cpp build、prompt、評估集與生成條件的完整配置。
- 其他模型/框架若沒有相同條件下的完整數據，不填空、不混用其他報告的結果；請到模型專節閱讀單模型消融。
- E2E、prefill、固定長度 decode、車機 API 往返是不同指標，不能互相代替。每個量測附上測試範圍與限制。

## 同條件跨模型比較

來源：[05 全模型公平消融報告](05_全模型消融實驗_20261126/全模型消融實驗報告.md)。共通條件：Jetson Orin NX 16GB / MAXN_SUPER、llama.cpp build-sm87、`/completion`、`-c 4096 -t 6 -ngl 99 -fa on`、KV q8_0、同一 prompt 與資料。test/holdout 為 124/30 題 EM；decode 使用 `ignore_eos` 固定生成 64 token；E2E 中位數取相同 124 題導航測試。

| 模型 / 配置 | MTP | RAM (GB) | Test EM (124) | Holdout EM (30) | Prefill (tok/s) | Decode 固定 64 (tok/s) | E2E 中位 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Gemma 4 E4B Q4_K_M | 關 | 10.0 | 0.823 | 0.700 | 219 | 13.3 | 1,207 |
| Gemma 4 E4B Q4_K_M | 開 | 10.3 | 0.823 | 0.700 | 248 | 18.2 | 907 |
| Gemma 4 E4B Q4_0 | 關 | 10.3 | 0.629 | 0.600 | 248 | 14.2 | 1,169 |
| Ornith 1.5 9B v6 Q4_K_M Nav-LoRA | 關 | 10.4 | 1.000 | 0.933 | 158 | 9.9 | 1,731 |
| Ornith 1.5 9B v6 Q4_K_M Nav-LoRA | 開 | 12.3 | 1.000 | 0.933 | 171 | 18.9 | 1,242 |
| Qwen 3.5 4B Q4_K_M | 關 | 9.6 | 0.806 | 0.700 | 242 | 12.7 | 979 |

**解讀限制：** Ornith v6 是導航 LoRA 微調模型；Gemma E4B 與 Qwen 3.5 4B 在這組測試中未微調。準確率差異混合了模型和訓練狀態，不應單獨解讀成架構差異。功耗、溫度、原始 JSON 與重跑指令見 05 報告。

Gemma 4 12B Nav-LoRA v7、Qwen 3.5 9B Edge-LLM 及 TensorRT Edge-LLM 等未在此 protocol 下測齊所有欄位，因此不列入主表，請參考各自實驗資料。

## LLM 單模型結果索引

此區只提供定位與重要脈絡，不把不同 workload 的數據排列成跨模型排名。

- **Gemma 4 E4B：** Q4_K_M + MTP 自然思考輸出調參最高 40.5 tok/s；05 的固定 64-token decode 測試為 18.2 tok/s，兩種 workload 不同。詳見 [模型 README](01_Gemma4_E4B_Google/README.md) 和 [極致化報告](06_Gemma4極致化_20261127/報告/總結.md)。
- **Ornith 1.5 9B v6 Nav-LoRA：** 同一 124 題測試 cache ON/OFF 均為 EM/F1 1.0000；30 題 holdout EM 0.9333。MTP 內含於 GGUF，不需外接 draft。詳見 [Ornith README](04_Ornith-1.5-9B/README.md)、[部署報告](04_Ornith-1.5-9B/ornith-v6-deploy-report.md) 和 [終端機配對實測](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/Ornith9B終端機實測.md)。
- **Gemma 4 12B Nav-LoRA v7：** 124 題 prompt/快取逐步優化結果及端到端、記憶體、橋接報告見 [12B 專節目錄](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/)。

## LIMO T35：07–11 歸檔時間線

五個目錄集中在 [`07-11_LIMO_T35_Archive_20261204/`](07-11_LIMO_T35_Archive_20261204/)，且各自是**完整的日期快照**，並非需依序套用的 patch。重複的程式、測試與部署檔案刻意保留，方便獨立閱讀、執行和驗證；最新歸檔為 11。

| 歸檔 | 本期範圍 | 主要實測/驗收 | 文件與原始資料 |
|---|---|---|---|
| **07 — 基準車機** | B1/1F/2F 三層共 33 個示範地點、Dijkstra 路徑 UI、ROS 2 文字規劃、Android Auto/CarPlay 資訊頁 | T35 Chrome：兩站新規劃 3 次平均 774.8 ms；六站 3 次平均 3,228.2 ms；跨樓層取消一站 2,158.0 ms。計時到使用者確認前，不含導航動畫/行駛。 | [總覽](07-11_LIMO_T35_Archive_20261204/07_LIMO_T35_UI_20261202/README.md) · [逐筆延遲](07-11_LIMO_T35_Archive_20261204/07_LIMO_T35_UI_20261202/data/latency.csv) · [部署手冊](07-11_LIMO_T35_Archive_20261204/07_LIMO_T35_UI_20261202/README_T35.md) |
| **08 — 動態重規劃** | 模擬中途新增/取消站點、Active/Candidate Plan、版本檢查、路段交接、備援順序與停等 | 六站首次規劃前後樣本各 3 次：E2E 平均 2,177.0 → 2,138.5 ms，但中位數 2,069.5 → 2,141.0 ms；小樣本、外部負載未控制，不能宣稱性能提升。獨立背景重規劃往返 1,095.6 ms。 | [總覽與限制](07-11_LIMO_T35_Archive_20261204/08_LIMO_T35_Dynamic_Replanning_20261203/README.md) · [導航邏輯](07-11_LIMO_T35_Archive_20261204/08_LIMO_T35_Dynamic_Replanning_20261203/docs/NAVIGATION_LOGIC.md) · [逐筆延遲](07-11_LIMO_T35_Archive_20261204/08_LIMO_T35_Dynamic_Replanning_20261203/data/latency.csv) |
| **09 — 語音與 DHU** | 本機 Breeze ASR 25/OpenVINO 語音輸入、文字編輯/同音建議、確認後任務預覽；DHU 2.1-linux 安裝紀錄 | 約 5.35 秒合成中文音訊：ASR API 冷啟動 28,983.7 ms（含載入/編譯）、暖機 5,732.7 ms；Chrome 暖機約 3,940 ms。已確認 DHU 版本與車機找到執行檔；手機投影尚待實測。 | [總覽與量測](07-11_LIMO_T35_Archive_20261204/09_LIMO_T35_Voice_DHU_20261203/README.md) · [語音操作/技術](07-11_LIMO_T35_Archive_20261204/09_LIMO_T35_Voice_DHU_20261203/docs/VOICE_NAVIGATION.md) · [安裝紀錄](07-11_LIMO_T35_Archive_20261204/09_LIMO_T35_Voice_DHU_20261203/docs/VOICE_DHU_INSTALL_LOG.md) · [ASR CSV](07-11_LIMO_T35_Archive_20261204/09_LIMO_T35_Voice_DHU_20261203/data/asr-latency.csv) |
| **10 — 資安與響應式 UI** | 區網 HTTPS、Host/Origin 檢查、資源限制、systemd 部署及 Chrome、Firefox、WebKitGTK 版面驗收 | 資安與跨瀏覽器結果和待驗收事項以快照文件為準；不含私鑰、憑證、模型權重、虛擬環境或原始錄音。 | [總覽](07-11_LIMO_T35_Archive_20261204/10_LIMO_T35_Edge_Security_Responsive_UI_20261203/README.md) · [資安驗收](07-11_LIMO_T35_Archive_20261204/10_LIMO_T35_Edge_Security_Responsive_UI_20261203/docs/EDGE_SECURITY.md) · [版面驗收](07-11_LIMO_T35_Archive_20261204/10_LIMO_T35_Edge_Security_Responsive_UI_20261203/docs/RESPONSIVE_UI.md) |
| **11 — 目前版** | 截至 2026-12-04 的語音導航、區網 HTTPS、資安加固、ROS 2/LLM 連線與跨瀏覽器版面 | 依各文件記錄區分已測項目與待雙端配合/現場驗收事項；11 保留為最新完整快照，不與 10 覆寫合併。 | [總覽](07-11_LIMO_T35_Archive_20261204/11_LIMO_T35_Current_Security_Responsive_20261204/README.md) · [資安驗收](07-11_LIMO_T35_Archive_20261204/11_LIMO_T35_Current_Security_Responsive_20261204/docs/EDGE_SECURITY.md) · [部署手冊](07-11_LIMO_T35_Archive_20261204/11_LIMO_T35_Current_Security_Responsive_20261204/README_T35.md) · [新機從零部署](07-11_LIMO_T35_Archive_20261204/11_LIMO_T35_Current_Security_Responsive_20261204/DEPLOY_FROM_SCRATCH.md) |

### 車機驗收界線

07–11 的路線、位置、電梯、行駛動畫和急停均為**模擬**；急停不是實車硬體安全功能。語音數據來自合成音訊，不代表真人或噪音環境的辨識品質。DHU 已安裝並可被啟動器找到，實際手機投影、觸控、音訊和拔線重連仍需現場驗收。HTTPS/資安文件中的環境設定及雙端連線仍依各歸檔列出的驗收狀態為準。T35 車機主要使用 ROS 2 topics；另行測試過的 TCP/UDP 並不是車機預設的主要規劃通訊路徑。

**要使用哪版？** 想看最初 UI 和基準量測選 07；要研究行駛中任務更新選 08；要閱讀語音/DHU 整合選 09；要看區網 HTTPS 與跨瀏覽器工作選 10/11，優先從 11 開始。操作步驟以所選版本目錄內的 `README_T35.md` 為準。

## 部署與重現入口

LLM 推論主要環境記錄為 Jetson Orin NX 16GB / MAXN_SUPER / CUDA 13.2 / llama.cpp SM87。車機歸檔以 T35/Ubuntu 22.04、ROS 2 Humble 為主。各專項報告說明當次環境，需按版本選擇資料夾，不要混用不同快照的程式和校驗檔。

```bash
# E4B + MTP（在 repo 根目錄）
bash 01_Gemma4_E4B_Google/方法C_llama.cpp_Q4KM_MTP/run-gemma4-mtp.sh

# T35 車機（先進入 07-11_LIMO_T35_Archive_20261204/ 下選定的版本目錄）
source /opt/ros/humble/setup.bash
bash start.sh
```

LLM 的共通測試與腳本在 05；E4B/12B/Ornith 詳細結果在 01、04、06；T35 五期的程式、安裝手冊、測試、`SHA256SUMS` 和逐筆資料各自在 `07-11_LIMO_T35_Archive_20261204/` 的 07–11 版本目錄中。
