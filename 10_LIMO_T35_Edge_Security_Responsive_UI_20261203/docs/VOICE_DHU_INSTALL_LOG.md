# T35 語音與 Android Auto DHU 安裝紀錄

2026-12-03，T35／Ubuntu 22.04，Intel Iris Xe。這台 T35 使用獨立 Python 虛擬環境執行語音辨識，並在使用者的 Android SDK 目錄安裝 Google DHU 2.1-linux。ROS 2 與車機服務仍由原本的 Python 啟動。

## DHU 是什麼

Desktop Head Unit（DHU）是 Google 提供的桌面車機模擬器。Android 手機透過 USB 將 Android Auto 畫面送到 DHU 的原生視窗。LIMO 的 Android Auto 頁負責找出、啟動和停止 DHU。Android Studio 的 SDK Manager 是一種下載方式。 `extras/google/auto/desktop-head-unit` 是相對於 SDK 目錄的啟動檔，`chmod +x` 會讓 Linux 允許執行該檔。[Google DHU 官方說明](https://developer.android.com/training/cars/testing/dhu)

## 實際的 DHU 安裝

| 項目 | T35 實測 |
|---|---|
| 官方套件 | `desktop-head-unit-linux-x64_r02.1.zip` |
| 官方套件 SHA-1 | `5d87eb87a1421e59d528eac1f5cdd406c0b39f51`，解壓前已比對 |
| 安裝目錄 | `~/Android/Sdk/extras/google/auto/` |
| 啟動檔 | `desktop-head-unit` 啟動腳本指向同目錄的 Google 執行檔 `desktop-head-unit.bin` |
| 私有函式庫 | Ubuntu `libc++1-14`、`libc++abi1-14`、`libunwind-14`，三個套件版本皆為 `1:14.0.0-1ubuntu1.1` |
| 版本與占用 | `2.1-linux`，build `2022-12-15-495552137`，安裝目錄約 13 MiB |
| 驗收 | 執行 `--version`、`bash start.sh --check`，並查詢 LIMO 的 Android Auto API 是否找到接收端。手機投影、觸控、音訊和拔線重連待手機實測。 |

這次從 [Google 官方下載點](https://dl.google.com/android/repository/desktop-head-unit-linux-x64_r02.1.zip) 取得 ZIP。在使用者目錄解壓，保留原有 `libusb-1.0.so.0`。Ubuntu 套件用 `apt-get download` 下載，再用 `dpkg-deb -x` 解到 DHU 的 `.runtime`。啟動腳本只為 DHU 程序設定 `LD_LIBRARY_PATH`，整次安裝使用一般帳號。

復查時執行：

```bash
"$HOME/Android/Sdk/extras/google/auto/desktop-head-unit" --version
bash start.sh --check
curl -fsS http://127.0.0.1:8765/api/android-auto
```

## 實際安裝的語音套件

| 套件 | 版本 | 作用 |
|---|---:|---|
| `optimum-intel` | 1.26.1 | 將 Transformers 模型轉為 OpenVINO IR |
| `openvino` | 2025.4.1 | CPU／GPU 推論執行期 |
| `openvino-genai` | 2025.4.1.0 | Whisper 語音解碼 |
| `openvino-tokenizers` | 2025.4.1.0 | 匯出 tokenizer 與 detokenizer |
| `nncf` | 2.19.0 | INT8 權重量化 |
| `torch`、`torchaudio` | 2.8.0+cpu | 匯出模型與執行 Silero VAD |
| `transformers` | 4.55.4 | 載入 Breeze Whisper 模型與 tokenizer |
| `numpy` | 2.2.6 | PCM 樣本處理 |
| `silero-vad` | 6.3 | 偵測人聲，裁掉錄音前後無人聲區間 |
| `rapidfuzz` | 3.14.5 | 地點名稱相似度比對 |
| `pypinyin` | 0.55.0 | 中文地點的同音建議 |

所有 Python 套件安裝在 `.venv-asr/`。實際安裝由 [語音導航手冊](VOICE_NAVIGATION.md) 的兩段 pip 指令重現。瀏覽器用 getUserMedia 與 AudioWorklet 擷取麥克風，因此專案不需要用 sounddevice 收音。

## 實際的語音模型、匯出與驗收

1. OpenVINO `Core.available_devices` 列出 CPU 和 Iris Xe GPU。T35 原有 `intel-opencl-icd` 與 OpenCL loader。
2. 下載 [Breeze ASR 25](https://huggingface.co/MediaTek-Research/Breeze-ASR-25)，來源 commit 為 `cffe7ccb404d025296a00758d0a33468bec3a9d0`，只下載推論所需的權重、設定與 tokenizer。來源約 2.9 GiB。
3. 首次以預設載入精度匯出因記憶體吃緊中止。改以 BF16 低記憶體載入後，用 NNCF 將 encoder 與 decoder 權重匯出為 INT8。之後另匯出 tokenizer 和 detokenizer。完整流程已整理成 [export_breeze_asr.py](../export_breeze_asr.py)。匯出結果約 1.5 GiB，虛擬環境約 1.7 GiB。
4. 本機 Python 維持編排導航。ASR 在獨立子程序以 `GPU` 執行，音訊經 VAD 後轉文字。UI 顯示可編輯逐字稿及同音建議。行駛中先預覽新增或取消的勾選，使用者確認後才發出背景重規劃。
5. 使用約 5.35 秒合成中文錄音驗收。API 首次辨識 **28,983.7 ms**，包含模型載入與編譯；暖機後 **5,732.7 ms**。網頁麥克風測試使用合成錄音輸入，送出錄音到收到文字 **約 3.94 秒**。這段時間和後續 ROS 2 規劃往返分開計算。
6. 合成音把「藥局」聽成「要局」時，系統提出「藥局」建議；當其他房名無法對應時，任務表單會阻止套用。手動修正後可預覽勾選，預覽期間沒有切換 Active Plan。真人辨識與環境噪音待現場驗收。

歸檔保留程式、文件、測試和量測資料。模型檔、虛擬環境、DHU 執行檔與測試 WAV 留在 T35。
