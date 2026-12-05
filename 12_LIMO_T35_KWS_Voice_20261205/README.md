# 12 — LIMO T35「小蔣」KWS 與語音確認（2026-12-05）

本目錄是完整可部署快照，延續 11 號車機並加入獨立中文 KWS、語音地點輸入、停頓自動送出、朗讀實際導航順序、肯定出發及否定重錄。導航與急停仍為模擬。模型權重、虛擬環境、真人音訊、TLS/SSH 私鑰沒有納入。

**使用方式：** 新機先閱讀 [從零部署](DEPLOY_FROM_SCRATCH.md)，完成 ASR 後執行 `bash scripts/setup_kws.sh`，再啟動 `bash start.sh`。待命時點選「啟用『小蔣』喚醒」，先說「小蔣」，等提示後說地點。

| 入口 | 內容 |
|---|---|
| [最新：只在窗口關閉時取消填字](docs/KWS_DIALOG_LIFECYCLE.md) | 一般操作與打字繼續收音、不覆蓋手動內容；關框／遲到結果隔離、舊路線確認保護及回歸截圖 |
| [語音誤判手動操作修正](docs/KWS_MANUAL_INTERRUPTION_FIX.md) | 先前事件分類修正紀錄；現行取消規則以上方窗口生命週期文件為準 |
| [KWS 可調參數與校準](docs/KWS_PARAMETERS.md) | CLI 預設／範圍、發音設定、需改程式的進階參數及單變因校準方式 |
| [KWS 與底層調度手冊](docs/KWS_NAVIGATION.md) | 每個模組、執行緒/程序、佇列與資源上限、確認／取消、安全、AOP 研究與現有限制 |
| [操作紀錄](data/kws-20261205/OPERATIONS.txt) | 安裝、下載、開發、失敗嘗試、測試與部署紀錄 |
| [NX 實際 HTTP／ROS 往返](data/kws-20261205/http-latency.json) | 舊版與新版各 3 次無快取實測；新版持續處理 KWS 靜音串流 |
| [實際 KWS 子程序正例](data/kws-20261205/real-worker-result.json) | 正式預設門檻成功偵測 eSpeak 語速 100 的「小蔣」；首包與逐包時間 |
| [正式門檻聲學樣本](data/kws-20261205/acoustic-default-025.json) | 不同速度的合成正例與一般語句負例，包含漏偵測 |
| [瀏覽器工作流測試結果](data/kws-20261205/browser-results.json) | 明確肯定、否定重錄、混合回答阻擋、手機尺寸與急停取消 |
| [Python 測試](data/kws-20261205/python-tests.txt)／[JS 測試](data/kws-20261205/js-tests.txt) | 26 項 Python（24 通過、2 略過）及 15 項 JS 全通過；另在實際 ASR venv [補跑 7 項語音測試](data/kws-20261205/asr-env-tests.txt)全通過 |
| [部署後服務檢查](data/kws-20261205/live-service-check.json) | 本機 8765 新增資源/API 取回結果 |
| [目前套件版本](data/kws-20261205/python-packages.json) | ASR 虛擬環境套件清單，包含測試用途工具；正式依賴以兩份 requirements 為準 |

## 操作畫面

以下截圖來自真正的新版瀏覽器 UI，但為了可重播，**UI 流程測試中的音訊、KWS、ASR、TTS 與 NX 回覆使用替身**。它們不能當成真人麥克風或真實聲學端到端成功的證明。實際 KWS 與 NX 實驗是上方另外連結的 JSON。

| 情境 | 畫面 |
|---|---|
| 啟用常駐聆聽 | ![聆聽小蔣](data/kws-20261205/screenshots/01-kws-listening.png) |
| 喚醒後打開文字規劃並提示說地點 | ![喚醒與輸入](data/kws-20261205/screenshots/02-awake-text-input.png) |
| 實際規劃順序顯示，等待肯定 | ![等待確認](data/kws-20261205/screenshots/03-route-awaits-confirmation.png) |
| 明確肯定後啟動模擬導航 | ![確認出發](data/kws-20261205/screenshots/04-confirmed-simulation.png) |
| 否定後重新輸入 | ![重新輸入](data/kws-20261205/screenshots/05-rejected-rerecord.png) |
| 390×844 手機尺寸確認頁 | ![手機確認](data/kws-20261205/screenshots/06-mobile-confirmation.png) |
| 急停使語音授權失效 | ![急停取消語音](data/kws-20261205/screenshots/07-estop-cancels-voice.png) |

## 驗收界線

正式預設門檻 `0.25` 在合成語速 100 的「小蔣」可觸發，但其他語速仍會漏偵測。沒有完成真人、距離、口音、噪音及誤喚醒率校準。CPU KWS 不代表 T35 有 Siri 的硬體 AOP；瀏覽器必須保持前景、系統不能休眠，沒有待機功耗測量。瀏覽器中文 TTS 需另外確認可用，朗讀錯誤會停止流程。

NX 六次真實請求都回傳「藥局→檢驗中心」。原服務 HTTP 平均 716.8 ms，新版平均 601.3 ms；樣本很小且 NX 負載未受控，不能宣稱效能提升或保證沒有影響。這是 Python HTTP client 計時，語音辨識、TTS、使用者確認不包含在內。

安全確認是對同一份路線的明確肯定，沒有說話者身分識別；舊確認、手動修改、急停、鎖定及背景頁都不能繼續啟動該次路線。實車安全控制尚未接入。

## 校驗與測試

```bash
sha256sum -c SHA256SUMS
bash start.sh --check
node --test tests/*.test.mjs
source /opt/ros/humble/setup.bash
python3 -B -m unittest discover -s tests -v
```

本期不增加 NX 通訊協定；仍使用 `/ornith/nav/request`、`/ornith/nav/response`，型別 `std_msgs/msg/String`。原有快取、版本管理、路段交接及手動輸入流程參考 `README_T35.md` 與 `docs/NAVIGATION_LOGIC.md`。
