# T35 本機語音辨識與任務更新

## 操作

1. 待命時開啟「文字規劃」或點地圖上的麥克風。可直接打字，或按「開始錄音」。等畫面顯示正在錄音再說話，說完按「結束錄音」。說話期間會更新暫定文字。
2. 最終辨識會填入可編輯文字。能唯一對應地圖的同音地點會自動校正，畫面也會顯示校正前文字。若出現地點建議，可點選採用或自己修正。確認文字後按「送出規劃」，確認路線後才開始模擬導航。
3. 行駛時打開「更新任務」。可直接勾選、取消勾選和新增地點，也可以說「取消護理站 A，新增藥局」。按「預覽指令變更」會先更新表單的勾選。再次確認後，按「套用更新」才啟動既有的背景重規劃。
4. 同名地點請附樓層，例如「取消地下一樓樓梯」。可說「取消目前目的地」。「不要取消」、條件句、不明地點和同時對同點新增及取消會要求修正。修改已預覽的文字會先還原該次預覽的勾選。
5. 錄音可取消，最多 15 秒。關閉視窗會停止麥克風並丟棄未完成的瀏覽器請求。任務交接規則、模擬急停及備用路線仍由既有導航邏輯控制。

## 從同區網的手機或電腦錄音

1. 將 T35 的公開 CA 憑證 `~/.config/limo/lan-tls/T35-LIMO-CA.cer` 從 T35 傳到使用的裝置，並在該裝置的瀏覽器或系統信任憑證中安裝。iPhone 或 iPad 手動安裝後，到「設定 → 一般 → 關於本機 → 憑證信任設定」啟用對 T35 LIMO Local CA 的完整信任。
2. 開啟 `https://192.168.0.121:8443/`，選「文字規劃 → 開始錄音」，並允許網站使用該裝置的麥克風。音訊透過 HTTPS 送到 T35，Breeze ASR 25 在 T35 辨識，回傳的文字仍需確認才會送出規劃。
3. 這張憑證涵蓋 `192.168.0.121`。若 T35 的 IP 變更，使用同一個 CA 重新簽發含新 IP 的伺服器憑證，更新啟動參數與網址即可。CA 私鑰 `ca.key` 與伺服器私鑰 `server.key` 都保存在 T35。

啟動區網 HTTPS 頁面的範例：

```bash
source /opt/ros/humble/setup.bash
bash start.sh --no-browser --lan 192.168.0.121/24 \
  --lan-tls-cert "$HOME/.config/limo/lan-tls/server.crt" \
  --lan-tls-key "$HOME/.config/limo/lan-tls/server.key"
```

`start.py` 在額外的 8443 埠提供 TLS，檢查連線來源 IP 屬於同子網，並驗證文字規劃與語音 POST 的 HTTPS Origin。HTTP 8765 的區網頁面可用文字規劃，麥克風請從 HTTPS 頁面使用。Android Auto 的裝置控制在 T35 本機頁面操作。參考 [W3C 音訊擷取規格](https://w3c.github.io/mediacapture-main/getusermedia.html)與 [Apple 憑證信任說明](https://support.apple.com/en-ie/102390)。

T35 以區網 IP 驗證 TLS 憑證及 ROS 2 規劃，並以 Chrome 和合成麥克風測到 HTTPS 頁面可顯示暫定字幕、取得最終辨識、校正同音地名並預覽任務；實體手機的憑證安裝與收音仍待該裝置驗證。

## 安裝與裝置

Breeze ASR 25 使用 MediaTek 的 Whisper 模型。以下命令把語音依賴裝進獨立環境，T35 的 Python 本機服務和 ROS 2 繼續使用原本的環境。

```bash
python3 -m venv .venv-asr
.venv-asr/bin/pip install 'torch==2.8.0+cpu' 'torchaudio==2.8.0+cpu' \
  --index-url https://download.pytorch.org/whl/cpu
.venv-asr/bin/pip install -r requirements-asr.txt
```

匯出程式以 BF16 載入模型來源及使用 NNCF 做 INT8 權重量化，避免匯出時先載入一份 FP32 權重。整個 OpenVINO 匯出目錄預設位於 `models/breeze-asr-25-int8`。

```bash
.venv-asr/bin/python export_breeze_asr.py
```

使用預設 Iris Xe GPU 時，先確認 OpenVINO 列出裝置：

```bash
.venv-asr/bin/python -c 'import openvino as ov; print(ov.Core().available_devices)'
source /opt/ros/humble/setup.bash
bash start.sh --asr-device GPU
```

可用 `--asr-model` 指定其他匯出路徑，或用 `--asr-device CPU` 明確切換裝置。有模型檔且依賴準備好時，首次辨識才載入模型。首次會包含模型載入和裝置編譯。INT8 在這裡指權重量化，記憶體占用和延遲需要實測。

### T35 驗收

2026-12-03 確認 OpenVINO 列出 Intel Iris Xe，匯出的 INT8 模型約 1.5 GiB。約 5.35 秒的合成語音在本機 API 首次辨識耗時 29.0 秒，包含模型載入及編譯，暖機後約 5.73 秒。瀏覽器以合成錄音輸入測得約 3.94 秒。這些樣本用來確認流程，現場噪音與真人地點辨識仍需用實體麥克風測試。

合成語音把「藥局」辨識成「要局」時，可以依地圖及句中的目的地位置校正。原句中的其他地點未能對應時，任務更新會要求修正。修正內容後可預覽勾選，舊路線會持續執行直到使用者確認。

即時草稿版以 Chrome 和合成麥克風音訊實測，從畫面顯示錄音到第一筆暫定文字為 10.30 秒，結束錄音到最終文字為 6.24 秒。最終稿將「新增要局」校正為「新增藥局」，含有未辨識地點的任務仍被攔截。這次模擬預覽原本的目的地持續有效。預覽速度依裝置負載與語音長度而異，首次模型準備時間另計。

同次驗收以 ROS 2 發送三次未使用快取的規劃，回覆順序為「藥局 → 檢驗中心」，Topic 往返 607.6、753.1、487.9 毫秒。T35 的 ROS 2 CLI 看得到兩個對端後，重啟預覽服務恢復網頁規劃。這次未確認原程序失去 DDS 探索的根因。

## 程式入口與防錯

| 邏輯 | 實作 |
|---|---|
| 收音與介面 | `site/speech-ui.js` 在使用者按下按鈕後才要求瀏覽器麥克風權限。AudioWorklet 取得 16 kHz 單聲道，轉成 PCM WAV 傳到同來源本機服務。這個流程不需 Python 的 sounddevice。 |
| 暫定辨識 | 開啟麥克風前，`POST /api/speech/warmup` 先載入模型。錄到 1.6 秒音訊後送第一筆暫定辨識，之後至少新增 1.4 秒音訊且上一筆已完成才送下一筆。每次用目前累積的 WAV 更新整句草稿，避免在短片段邊界切斷地名。GPU 辨識時間會影響畫面更新頻率。 |
| 本機 ASR | `start.py` 的 `/api/speech/transcribe` 接收 WAV 和地點清單。 `speech_asr.py` 驗證格式與長度，在獨立 Python 程序使用匯出模型。錄音在記憶體處理；送往 ROS 2 的資料是使用者確認後的文字或地點順序請求。 |
| 人聲偵測 | `speech_worker.py` 用 Silero VAD 去掉前後無人聲區間，沒有足夠人聲時回報重錄。VAD 不會區分說話者，也無法保證排除混在語音裡的警報或背景人聲。 |
| 地名校正 | `speech_worker.py` 以 pypinyin 和 RapidFuzz 比對已知地點。在「去」「前往」「取消」「新增」等動詞之後，且候選地名後面接停頓、連接詞或句尾時，唯一完全同音的地名才會自動校正。近音保留成建議，同音有多個候選時保留原字。校正不改寫動作、否定詞或順序。 |
| 最終稿標點 | `punctuate_navigation()` 在明確的任務或到訪分句之間補「，」，並把兩邊皆為地圖地點的並列連接詞改成「、」。原始辨識仍在畫面上可核對，任務預覽會繼續驗證所有地點。 |
| 行駛中更新 | `site/speech-tasks.js` 只解析明確的新增或取消。 `openTaskUpdate()` 先更新表單草稿，`scheduleReplan()` 仍由「套用更新」觸發。 |
| 計時 | 最終辨識時間從結束錄音到收到最終文字，包含等待進行中的暫定辨識。ROS 2 規劃往返從之後送出規劃請求開始計算，兩者獨立。 |

延伸任務與交接規則見 [導航邏輯與延伸手冊](NAVIGATION_LOGIC.md)。模型規格與匯出方式見 [Breeze ASR 25 模型卡](https://huggingface.co/MediaTek-Research/Breeze-ASR-25)、[Optimum Intel 匯出文件](https://huggingface.co/docs/optimum-intel/en/openvino/export)。
