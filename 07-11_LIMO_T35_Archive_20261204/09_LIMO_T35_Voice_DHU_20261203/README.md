# LIMO T35 本機語音導航與 Android Auto DHU：歸檔 09

**歸檔日期：2026-12-03。** 本目錄是目前較新的完整 T35 車機快照，延續 [07 基準 UI](../07_LIMO_T35_UI_20261202/README.md) 與 [08 動態重規劃模擬](../08_LIMO_T35_Dynamic_Replanning_20261203/README.md)，增加本機 Breeze ASR 25 語音輸入、明確任務指令預覽/同音建議，以及 T35 上 Android Auto Desktop Head Unit (DHU) 2.1-linux 的安裝紀錄。

> 三個目錄是可獨立閱讀的完整日期快照，不是需要覆蓋合併的 patch。模型權重、DHU 執行檔、測試錄音與 `.venv-asr` 留在 T35；本歸檔提供程式、文件、套件依賴與逐筆測試數據。

## 本期新增

| 範圍 | 歸檔內容 |
|---|---|
| 本機語音輸入 | 瀏覽器錄音後送至同源本機服務；Breeze ASR 25 透過 OpenVINO 在 Iris Xe GPU 執行，辨識稿可編輯。 |
| 任務指令預覽 | 可解析明確新增/取消指令，依地點詞典提供同音建議；使用者確認/預覽後才更新任務，不因 ASR 結果直接套用導航變更。 |
| 行駛中更新 | 沿用 08 的背景重規劃、計畫版本與路段交接邏輯；語音指令需要確認後才進入既有更新流程。 |
| Android Auto | 記錄 T35 安裝 Google DHU 2.1-linux 與套件，車機啟動器可找到 DHU。DHU 是桌面接收器，不代表手機投影已實際驗收。 |

## ASR 延遲量測

2026-12-03 使用約 **5.35 秒合成中文錄音**進行流程測試，ASR 時間與之後的 ROS 2 規劃往返分開計算。數據是流程驗證的小樣本，不能代表真人、噪音環境或其他硬體的辨識品質/效能。

| 客戶端/狀態 | 樣本數 | 音訊裝置 | ASR 往返 (ms) | 模型推論 (ms) | 說明 |
|---|---:|---|---:|---:|---|
| Python API 冷啟動 | 1 | OpenVINO GPU | 28,983.7 | 7,532.1 | 往返包含模型載入與編譯 |
| Python API 暖機 | 1 | OpenVINO GPU | 5,732.7 | 5,636.3 | 模型已載入 |
| Chrome 暖機 | 1 | OpenVINO GPU | 約 3,940 | 未拆分 | 由 UI 顯示值記錄 |

逐筆來源為 [data/asr-latency.csv](data/asr-latency.csv)。單次 Chrome 值和 Python API 的計時路徑/拆分不同，不宜當作兩種客戶端的嚴格排名。

## 安裝與驗收狀態

- **ASR 模型：** 由 `export_breeze_asr.py` 以 BF16 低記憶體載入，再用 NNCF 將 encoder/decoder 權重量化輸出為 OpenVINO INT8；模型與匯出目錄不納入 repo。環境與步驟見 [VOICE_NAVIGATION.md](docs/VOICE_NAVIGATION.md) 和 [VOICE_DHU_INSTALL_LOG.md](docs/VOICE_DHU_INSTALL_LOG.md)。
- **ASR 驗收：** 合成語音曾將「藥局」辨識成「要局」，系統提供「藥局」同音建議。真人口音、實際環境噪音和真實麥克風流程仍待 T35 現場驗收。
- **DHU 驗收：** 已檢查 DHU 2.1-linux 版本、啟動器可找到接收端；手機 USB 投影、觸控、音訊與拔線重連尚待實機驗收。
- **車機安全範圍：** 地圖、車輛定位、電梯、行駛動畫和急停仍屬模擬；急停不是實車硬體安全功能。語音/規劃延遲也不含真實車輛執行。

## 檔案導覽

| 路徑 | 內容 |
|---|---|
| [README_T35.md](README_T35.md) | T35 部署、語音啟動與 DHU 操作手冊 |
| [docs/VOICE_NAVIGATION.md](docs/VOICE_NAVIGATION.md) | 語音 UI、模型匯出、確認流程與模組分工 |
| [docs/VOICE_DHU_INSTALL_LOG.md](docs/VOICE_DHU_INSTALL_LOG.md) | 實際安裝版本、DHU 與驗收紀錄 |
| [docs/NAVIGATION_LOGIC.md](docs/NAVIGATION_LOGIC.md) | 任務狀態、動態重規劃與安全交接邏輯 |
| `speech_asr.py`、`speech_worker.py`、`export_breeze_asr.py` | 本機辨識、工作程序與模型匯出 |
| `site/speech-*.js`、`site/dynamic-navigation.js` | 收音 UI、指令預覽與模擬導航更新 |
| `requirements-asr.txt`、`data/asr-installed-versions.txt` | ASR 安裝依賴與當次完整環境版本紀錄 |
| `data/asr-latency.csv` | 合成音訊逐筆辨識延遲 |
| `tests/` | 語音解析、導航、ROS 2、瀏覽器與 DHU 測試 |
| `SHA256SUMS` | 主要歸檔程式、文件與測試檔校驗值 |

在 T35/Ubuntu 22.04 執行的完整步驟見部署手冊；核心指令如下：

```bash
source /opt/ros/humble/setup.bash
bash start.sh --check
sha256sum -c SHA256SUMS
node --test tests/*.test.mjs
ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=87 python3 -B -m unittest discover -s tests -v
```

## 歸檔時間線

- [07 — 基準車機 UI 與初始規劃量測](../07_LIMO_T35_UI_20261202/README.md)
- [08 — 動態重規劃模擬與延遲前後對照](../08_LIMO_T35_Dynamic_Replanning_20261203/README.md)
- **09 — 本機語音導航與 Android Auto DHU：本目錄**

> UI 執行畫面快照：[查看此版本畫面](../screenshots/09_LIMO_T35_Voice_DHU_20261203.png)（1440×960 Chromium 模擬畫面，非實車照片）。
