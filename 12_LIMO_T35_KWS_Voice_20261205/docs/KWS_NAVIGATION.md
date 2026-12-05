# 「小蔣」KWS 喚醒、語音確認與執行調度

日期：2026-12-05。適用於 T35 模擬車機；實車、Nav2、硬體急停沒有接入此功能。

## 使用流程

1. 重新整理頁面，在待命且沒有對話框時按「啟用『小蔣』喚醒」，允許麥克風。只有明確開啟後才開始常駐收音。
2. 先說「小蔣」，等「我在，請說出要導航的地點」提示結束，再說地點。喚醒詞與命令須分開說；本版不保留喚醒前音訊，也不支援連說喚醒詞與命令。
3. 語音填入文字規劃框；有至少 0.25 秒高於 RMS 門檻的音訊後，連續 1.2 秒安靜自動結束。單次最多 15 秒；7 秒完全沒有高於門檻的音訊會取消。這是聲學結尾啟發式，實際 ASR 還會使用 Silero VAD 驗證人聲。
4. ASR 回覆後使用同一個 ROS 2 文字規劃 API，關閉快取。收到地圖可對應的站點後，才唸出實際順序並問「這些地點正確嗎？」。
5. 說「正確」「對」「對的」「是」「是的」「沒錯」或「確認」，才會在安全狀態再次檢查通過後開始**模擬**導航。說「不對」「錯誤」「錯了」「不是」「不正確」「重新輸入」「重來」「取消」或「不要」，會丟棄該次語音路線並重新詢問地點。
6. 其他回答不會開始導航；詢問重試一次後仍不明確就關閉語音流程。「正確但是取消」「不要開始導航」等混合語句不會被當成肯定。
7. 一般點擊、聚焦或打字不再直接取消收音；關閉原文字規劃窗口才取消該次填字。打字期間的辨識結果另列供核對，不覆蓋手動內容。急停、鎖定、停止聆聽及切背景仍會停止流程，舊語音確認不得啟動已改的路線。詳見 [窗口生命週期規則](KWS_DIALOG_LIFECYCLE.md)。

取消／否定後仍可用「停止聆聽」或其他手動操作結束。語音模式目前只從待命開始；行駛中維持原有「更新任務」的手動／語音預覽及套用規則。沒有語者身分驗證，旁人的語音仍可能被辨識，因此不能用作實車的唯一操作授權。

完整參數預設、調整方向、發音檔覆寫、串流/收尾參數與校準順序見 [KWS 參數手冊](KWS_PARAMETERS.md)。

## 新機安裝

先依 `README_T35.md` 和 `DEPLOY_FROM_SCRATCH.md`（目前版歸檔內）建立 `.venv-asr`、Breeze OpenVINO INT8 模型及必要 GPU 驅動。KWS 本身只用 CPU，不需要 GPU。

```bash
bash scripts/setup_kws.sh
source /opt/ros/humble/setup.bash
bash start.sh
```

安裝腳本固定 `sherpa-onnx==1.12.40`（wheel 會安裝同版 sherpa-onnx-core），下載 Wenetspeech 3.3M 中文 Zipformer KWS 2024-01-01 模型，並檢查壓縮包 SHA-256：

```text
b2f7c89690dc8ce4c6ed6afeab7cd800c36ad1421fb6b6302b4a4b194cf7f35f
```

模型來源：https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01.tar.bz2

壓縮包解開約 36 MiB（含多組模型與範例）；執行只讀 epoch-12/avg-2/chunk-16/left-64 的 INT8 encoder、decoder、joiner 及 `tokens.txt`。約 4.8 MiB 的三份 IR 權重不能等同程序 RSS。`config/kws-keywords.txt` 保存「小蔣」拼音及三聲連讀的候選發音，回傳名稱固定為「小蔣」。模型 README 標示 Apache License 2.0，部署仍應保留其授權說明。

預設門檻是 `0.25`、keyword score 是 `1.5`。可明確調整：

```bash
bash start.sh --kws-model models/kws --kws-threshold 0.25 --kws-score 1.5
```

門檻較低可能增加誤喚醒，不能因少數合成音成功就宣稱已校準真人。現場請蒐集多人、不同距離與噪音下的正例和一般對話負例，再比較漏偵測和每小時誤喚醒次數。

瀏覽器需有 AudioWorklet、16 kHz AudioContext、麥克風授權和可用中文 SpeechSynthesis 語音。瀏覽器朗讀引擎可能使用系統或瀏覽器供應商的服務；本程式沒有新增雲端 TTS API，不能保證瀏覽器 TTS 離線。朗讀失敗／逾時會取消流程，保留手動輸入。區網裝置必須使用受信任 HTTPS，設定方式沿用 `docs/VOICE_NAVIGATION.md`。第一次安裝須連網下載模型與套件，之後 KWS/ASR 由 T35 執行。

## 底層分工與調度

```text
瀏覽器麥克風 → AudioWorklet（16 kHz mono；50 ms 一包）
  ├─ 聆聽時 → 每 0.5 秒送 PCM 到 /api/kws → 獨立 CPU KWS 子程序
  └─ 喚醒後 → 暫停 KWS → RMS 收尾 → Breeze ASR 子程序 → 文字規劃
              → ROS 2 request/response → 路線驗證 → 朗讀實際順序
              → 重新收音確認 → 身分/路線狀態檢查 → 模擬導航
```

這裡的「狀態檢查」是車輛鎖定、急停及路線有效性；不是說話者身分認證。

| 執行單位 | 執行方式與上限 | 目的 |
|---|---|---|
| 音訊擷取 | 瀏覽器 AudioWorklet；每 800 樣本傳一包（50 ms） | 避免每個 128 樣本 render quantum 都通知主執行緒 |
| KWS | `kws_worker.py` 獨立程序，sherpa CPU `num_threads=1`，OMP/BLAS 各 1，Linux nice +5 | 比大型 ASR 小；不占 GPU。nice 不是即時排程，也不保證最大延遲 |
| 串流管理 | 每瀏覽器只允許一筆請求在途，佇列最多 1 秒；落後則停止聆聽 | 限制延遲和記憶體，避免無限堆積 |
| KWS 服務 | 非阻塞鎖；最多 4 個串流，15 秒閒置後在下一次請求清理 | 避免不同裝置混合音訊和無限新增串流；忙碌時回覆 409 |
| ASR | 既有 Breeze/OpenVINO 子程序；Torch 1 thread、OMP 2、OpenBLAS 1；單次辨識鎖 | 喚醒前不發 ASR 請求；喚醒後先 warmup，再收地點 |
| ROS 2 | 既有 executor thread、Future、請求配對和逾時 | KWS 不插入原本 ROS topic 發布/回覆鏈，也不增加一次 NX 呼叫 |
| TTS | 瀏覽器 SpeechSynthesis | 朗讀及其結束後 600 ms 不收指令，減少自身回音干擾 |
| UI | 主執行緒狀態機；沒有固定 CPU affinity、SCHED_FIFO 或 busy loop | 保持急停與手動操作可中止語音授權 |

啟用後可在前景頁持續聆聽，頁面隱藏立即停止，成功出發後也關閉喚醒。音訊只在記憶體傳遞，不在伺服器保存 WAV；啟用時區網音訊會經 HTTPS 傳到 T35，並非在手機本地做 KWS。瀏覽器背景節流、鎖屏、休眠和關頁不能持續可靠聆聽。

## AOP 的適用範圍

Apple 官方 Siri 架構使用麥克風可達的低功耗 Always On Processor 做第一階段喚醒，必要時才啟動較大型處理。T35 本次使用的是一般 Linux CPU 的軟體分層，沒有接入可獨立工作的音訊 DSP/AOP，也不會在 T35 主機休眠時喚醒它。

若要真正的低功耗常駐：需確認 T35 音訊硬體是否有可用 DSP/驅動，或加裝支援自訂中文喚醒詞的 MCU/DSP 麥克風模組，以中斷、USB 或 GPIO 通知主機。還需驗證音訊前置緩衝、主機喚醒、喚醒延遲與待機功耗；目前沒有電力儀表測試，不能提出瓦數或功耗降低比例。

## 安全與延遲邊界

`/api/kws` 沿用本機／HTTPS 麥克風來源限制、Host/Origin 和同子網限制。區網 HTTP 不開放音訊。每個來源每分鐘最多 180 次 KWS 請求；每段限制 16 kHz PCM、最多 1 秒（32000 bytes），session id 16–64 個英數／連字號。不存在的 KWS 模型回 503，不會降級成雲端語音辨識。

肯定只適用於剛唸過的同一份 route 物件；開始前再次核對急停、鎖定、執行中及 pending plan。一般互動不取消收音；原窗口關閉／被替換與安全控制會停止流程。手動改字或路線時保留內容，並禁止舊語音授權自動提交。現行規則見 [窗口生命週期](KWS_DIALOG_LIFECYCLE.md)；[先前誤判修正](KWS_MANUAL_INTERRUPTION_FIX.md)保留作歷史紀錄。這仍只保護模擬 UI，不能替代真實機器人的 Nav2、障礙物及硬體保護。

ROS 往返與原先 UI 計時定義不變。完整語音流程另增加喚醒、模型 warmup、收音、ASR、TTS 及使用者確認時間；不能拿整段語音互動時間與純文字 HTTP/ROS 往返直接比較。

## 本次驗證與限制

- JS：15 tests 通過。Python：26 tests，24 通過、2 因系統 Python 缺少 ASR 套件而略過；另外在實際 `.venv-asr` 補跑語音測試，7 項全通過（含原先略過的地名校正）。含原有 10 種視窗尺寸的 browser smoke test。
- UI 工作流：桌面 1440×960、手機 390×844；喚醒→文字框→路線→明確肯定→出發、否定→重錄、混合回答→禁止出發、急停→取消授權均通過。這組 UI 測試用假的麥克風、KWS、ASR、TTS 與 NX 回覆，不是聲學端到端驗收。
- 真實 KWS 模型已載入 CPU；獨立子程序以預設門檻成功回傳「小蔣」（合成音語速 100），首包含程序載入約 640.81 ms，其後每個 0.5 秒包的子程序往返約 6.52–14.02 ms。原始結果在 `real-worker-result.json`。1 秒靜音的獨立初步 decode 約 14.38 ms。此值不含程序載入、HTTP、音訊緩衝，不能當作喚醒延遲。
- eSpeak 合成中文：原門檻 0.35 和 0.15 的正例均未檢出；正式預設 0.25 加入連讀發音後可偵測語速 100 的「小蒋／小蔣」，其他語速仍有漏偵測（繁簡兩個文字可能產生相同合成音，不能當成獨立說話者樣本）。詳見 JSON。門檻 0.05、score 2.0 可偵測其中語速 160 的「小蒋／小蔣」，其他語速仍有漏偵測；本組一般語句負例未誤喚醒。這批樣本不足以估計真人準確率，沒有把 0.05 設為預設。
- 曾嘗試用 edge-tts 7.2.7 產生較自然合成音，服務回 403，未用於正式功能。這是測試工具安裝，正式 KWS 不依賴 edge-tts 或該服務。
- NX 實際無快取文字規劃：舊服務 8765／新服務 8877 各 3 次，新服務持續處理 0.5 秒 KWS 靜音區塊。六次皆回「藥局→檢驗中心」；HTTP／ROS 原始數據在 `data/kws-20261205/http-latency.json`。這是 Python HTTP client 計時，並非瀏覽器計時。樣本少、NX 負載未受控，不能宣稱效能提升或完全無性能影響。
- 未完成：真人「小蔣」正負例校準、長時間噪音環境、不同裝置實體麥克風/TTS、功耗，以及實際真人喚醒到確認出發的整段驗收。

## 檔案與延伸入口

| 檔案 | 責任 |
|---|---|
| `kws_service.py` | Python HTTP 到 KWS 子程序；鎖、格式、程序重啟與 15 秒回覆期限 |
| `kws_worker.py` | sherpa CPU 模型、串流隔離／過期、解碼與關鍵詞事件 |
| `config/kws-keywords.txt` | 喚醒詞發音與回傳名稱 |
| `site/voice-policy.js` | 嚴格肯否詞與聲學結尾規則，可獨立測試 |
| `site/wake-navigation.js` | 麥克風生命週期、收音狀態、KWS/ASR/TTS 呼叫、確認與取消 |
| `site/app.js` 的 mountWakeNavigation adapter | 既有文字框、規劃、路線版本物件與安全提交 |
| `tests/kws-browser-capture.mjs` | 專用 Chrome remote-debugging 9223 + preview 8877 的 UI 替身測試及截圖 |
| `tests/kws-acoustic-probe.py` | 使用實際 KWS 與 eSpeak 合成語音的門檻實驗；支援 --espeak / --threshold / --score / --output |
| `data/kws-20261205/` | 原始測試資料與圖片，無真人錄音 |

## 研究來源

- Apple：Voice Trigger System for Siri（AOP、分階段觸發）：https://machinelearning.apple.com/research/voice-trigger
- Apple：Hey Siri on-device DNN trigger：https://machinelearning.apple.com/research/hey-siri
- sherpa-onnx 自訂 KWS：https://k2-fsa.github.io/sherpa/onnx/kws/index.html
- 中文預訓練模型：https://k2-fsa.github.io/sherpa/onnx/kws/pretrained_models/index.html
- Python KWS 範例：https://github.com/k2-fsa/sherpa-onnx/blob/master/python-api-examples/keyword-spotter.py
