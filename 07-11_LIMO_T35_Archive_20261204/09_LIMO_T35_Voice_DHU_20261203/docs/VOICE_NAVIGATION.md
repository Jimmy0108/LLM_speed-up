# T35 本機語音辨識與任務更新

## 操作

1. 待命時開啟「文字規劃」或點地圖上的麥克風。可直接打字，或按「開始錄音」，說完按「結束並辨識」。
2. 語音會填入可編輯文字。若出現同音建議，可點選採用或自己修正。確認文字後按「送出規劃」，確認路線後才開始模擬導航。
3. 行駛時打開「更新任務」。可直接勾選、取消勾選和新增地點，也可以說「取消護理站 A，新增藥局」。按「預覽指令變更」會先更新表單的勾選。再次確認後，按「套用更新」才啟動既有的背景重規劃。
4. 同名地點請附樓層，例如「取消地下一樓樓梯」。可說「取消目前目的地」。「不要取消」、條件句、不明地點和同時對同點新增及取消會要求修正。修改已預覽的文字會先還原該次預覽的勾選。
5. 錄音可取消，最多 15 秒。關閉視窗會停止麥克風並丟棄未完成的瀏覽器請求。任務交接規則、模擬急停及備用路線仍由既有導航邏輯控制。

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

合成語音把「藥局」辨識成「要局」時，畫面提供「藥局」的同音建議。原句中的其他地點未能對應時，系統拒絕套用。修正內容後可預覽勾選，舊路線會持續執行直到使用者確認。

## 程式入口與防錯

| 邏輯 | 實作 |
|---|---|
| 收音與介面 | `site/speech-ui.js` 在使用者按下按鈕後才要求瀏覽器麥克風權限。AudioWorklet 取得 16 kHz 單聲道，轉成 PCM WAV 傳到同來源本機服務。這個流程不需 Python 的 sounddevice。 |
| 本機 ASR | `start.py` 的 `/api/speech/transcribe` 接收 WAV 和地點清單。 `speech_asr.py` 驗證格式與長度，在獨立 Python 程序使用匯出模型。錄音在記憶體處理；送往 ROS 2 的資料是使用者確認後的文字或地點順序請求。 |
| 人聲偵測 | `speech_worker.py` 用 Silero VAD 去掉前後無人聲區間，沒有足夠人聲時回報重錄。VAD 不會區分說話者，也無法保證排除混在語音裡的警報或背景人聲。 |
| 同音建議 | `speech_worker.py` 以 pypinyin 和 RapidFuzz 比對已知地點。只有文字建議，點擊後填入編輯框，仍需確認。 |
| 行駛中更新 | `site/speech-tasks.js` 只解析明確的新增或取消。 `openTaskUpdate()` 先更新表單草稿，`scheduleReplan()` 仍由「套用更新」觸發。 |
| 計時 | 辨識時間從送出錄音到收到文字。規劃往返從之後送出規劃請求開始計算，兩者獨立。 |

延伸任務與交接規則見 [導航邏輯與延伸手冊](NAVIGATION_LOGIC.md)。模型規格與匯出方式見 [Breeze ASR 25 模型卡](https://huggingface.co/MediaTek-Research/Breeze-ASR-25)、[Optimum Intel 匯出文件](https://huggingface.co/docs/optimum-intel/en/openvino/export)。
