# KWS 參數、調整方式與校準紀錄

2026-12-05。依目前 `start.py`、`kws_service.py`、`kws_worker.py`、`site/wake-navigation.js`、`site/voice-policy.js` 與實際安裝的 sherpa-onnx **1.12.40** 核對。本次只補文件，不變更正式參數。

## 1. 目前啟動器已開放的參數

| 參數 | 正式預設 | 本專案接受範圍 | 作用與調整方向 |
|---|---|---|---|
| `--kws-threshold` | `0.25` | `0 < threshold <= 1` | 關鍵詞解碼序列的聲學觸發門檻。較低通常更容易觸發，也可能誤喚醒；較高較嚴格，也可能漏偵測。不是「25% 正確率」或使用者可信度。 |
| `--kws-score` | `1.5` | `0 < score <= 5` | Beam search 中關鍵詞路徑的加分（boosting score）。較大使關鍵詞路徑較容易保留，通常更容易喚醒，也可能增加誤喚醒。不是音量增益。 |
| `--kws-model` | 專案內 `models/kws` | 可讀取的模型目錄 | 替換模型來源；現有載入器固定 epoch-12/avg-2/chunk-16/left-64 INT8 三個 ONNX 檔名及 `tokens.txt`。不能只換成任意其他架構的模型目錄。 |
| `--asr-python` | 專案內 `.venv-asr/bin/python` | 可執行 Python 路徑 | KWS 與 Breeze ASR 子程序共同使用的 Python；必須安裝 `requirements-asr.txt` 和 `requirements-kws.txt`。它不是 KWS 敏感度參數。 |

典型設定（先停止佔用同一埠的服務）：

```bash
source /opt/ros/humble/setup.bash
bash start.sh --kws-threshold 0.25 --kws-score 1.5
```

想試稍敏感的門檻，先固定 score，只變一個因素：

```bash
bash start.sh --kws-threshold 0.20 --kws-score 1.5
```

如果還是常漏，再測 `0.15`；不要把它當成已驗證最適值。需要調 score 時先固定 threshold，例如逐一比較 `1.0 / 1.5 / 2.0`。低門檻 `0.05` 只曾用於合成音探索，沒有設成正式預設。

CLI 參數在程序啟動時讀取；KWS 子程序首次音訊時才延遲建立。更改後需重啟車機服務，而不是只重整網頁。若使用 systemd，應更改該服務的 ExecStart／drop-in 參數再 reload/restart；另開終端機執行命令不會改動既有服務，且可能遇到 8765 埠已佔用。

`--asr-device GPU/CPU` 僅選擇 Breeze ASR 裝置；**不會將 KWS 改成 GPU**。KWS 目前固定 CPU。

## 2. 喚醒詞與發音設定

檔案：`config/kws-keywords.txt`。目前兩行：

```text
x iǎo j iǎng @小蔣
x iáo j iǎng @小蔣
```

第一行是原本三聲發音；第二行提供三聲連讀時的候選發音。字串使用這個模型 `tokens.txt` 所定義的聲母／韻母單位，不是把任意中文字直接填進檔案。增加發音候選有機會改善漏偵測，也擴大接受的聲音範圍，須同步測負例。

上游 keywords file 支援每行指定 `:score` 與 `#threshold`，例如：

```text
x iǎo j iǎng :1.5 #0.25 @小蔣
x iáo j iǎng :1.5 #0.25 @小蔣
```

此例只是格式說明，**目前正式檔案沒有每行數值覆寫**，所以使用 CLI 傳入的全域設定。若新增每行覆寫，CLI 全域值將不再決定該行的數值；兩行發音需要一起確認，避免只改一行而誤判調參效果。讀取在建立 KWS worker 時進行，修改後應重啟服務。

現有 `kws_worker.py` 把任何匹配事件回傳名稱固定為「小蔣」，因此它適合現在這一個喚醒詞的多發音候選。若要支援不同喚醒詞、不同操作，除了 keywords file，還要修改回傳值和前端分派，不能只新增文字行就假設已支援多個命令。

## 3. 模型解碼參數：需改程式，尚未開放 CLI

下表是實際版本的 `sherpa_onnx.KeywordSpotter` 參數。明確區分本程式設定與套件預設，不能把它們當成已有的 `start.sh` 選項。

| 項目 | 現在值／來源 | 用途及限制 |
|---|---|---|
| `num_threads` | **程式明設 1** | KWS CPU 推論執行緒數。增加可能縮短 decode，但可能與 UI、ROS、ASR 搶 CPU。須改 `kws_worker.py`。 |
| `provider` | **程式明設 `cpu`** | 執行裝置；不能直接假設此 wheel／此模型支援 GPU。 |
| `sample_rate` | 套件預設 `16000`；音訊管線也固定 16 kHz | 模型特徵取樣率。單改此值會與前端與 PCM 協定不一致，不是一般靈敏度旋鈕。 |
| `feature_dim` | 套件預設 `80` | 特徵維度，需符合模型；不要當效能調參任意更改。 |
| `max_active_paths` | 套件預設 `4` | 解碼保留的搜尋路徑數；增加可能保留更多候選，但增加運算，效果需重新量測。 |
| `num_trailing_blanks` | 套件預設 `1` | 尾端 blank 的解碼設定；單位是模型的 blank 步數，**不是 1 秒靜音**。更改須驗證觸發時間與誤報。 |
| `tokens`／encoder／decoder／joiner | 程式依 `--kws-model` 組固定檔名 | 必須是互相相容的模型與 token 表，不能混不同訓練版本。 |
| Linux nice | 程式嘗試 `os.nice(5)` | 降低 CPU 排程優先權；不是即時排程或固定 CPU 核心，亦不保證延遲上限。 |
| OMP／OpenBLAS threads | 程式明設各 `1` | 限制數值函式庫的執行緒擴張，與 `num_threads` 為不同控制層。 |

## 4. 串流與資源參數：目前寫在程式中

| 項目 | 現值 | 修改位置與連動關係 |
|---|---|---|
| AudioWorklet 傳回包大小 | 800 samples＝50 ms | `site/speech-capture.js`。影響主執行緒喚醒頻率；與 HTTP 傳送包不是同一件事。 |
| KWS HTTP 傳送門檻 | 8000 samples＝0.5 秒 | `site/wake-navigation.js`。正常約每分鐘 120 次；較短能降低等待但會增加 HTTP 開銷與限流壓力。 |
| 前端待送音訊上限 | 16000 samples＝1 秒 | 同上；超出就停止聆聽，以免累積過期音訊。只允許一筆 KWS 請求在途。 |
| 單次 API PCM | 320–32000 bytes，偶數長度 | `start.py`，16 kHz／16-bit mono；對應 10 ms–1 秒音訊。改傳送包大小須同步檢查上限。 |
| KWS HTTP JSON body | 最大 50000 bytes | `start.py`，包含 PCM 的 Base64 與 session 欄位。 |
| 區網 KWS 限流 | 每來源、每入口每分鐘 180 次 | `start.py`；同來源多分頁可能共用額度。不要縮短音訊包後忘了同步檢查限流。 |
| KWS 回覆等待 | 15 秒 | `kws_service.py`；逾時會停止 worker。這是故障期限，不是目標喚醒延遲。 |
| 同時保存的 KWS 串流 | 最多 4 個 | `kws_worker.py`；服務鎖仍序列化實際解碼，並非 4 個同時推論程序。 |
| 串流閒置過期 | 15 秒 | 同上；在下一次音訊請求時清理。前端喚醒後不再送 KWS，不影響已開始的 ASR 流程。 |

串流批次延遲、HTTP 排程與模型內部視窗都影響喚醒反應；`kws_ms` 只量 worker 內的一段處理，不含完整延遲。

## 5. 說完地點後的收尾及確認參數

這些是**喚醒之後**的語音互動參數，不是辨識「小蔣」本身的參數。

| 項目 | 現值 | 調整影響 |
|---|---|---|
| RMS 聲音門檻 | `0.015`（正規化浮點樣本） | 在 `site/voice-policy.js`。降低可接收較小聲，也可能把背景噪音當成發聲；不是神經網路 VAD 機率。 |
| 最低有聲樣本 | 累積 0.25 秒 | 同上；此處是高於 RMS 門檻的累積時長，不要求全部連續。真正 ASR 仍經 Silero VAD。 |
| 說完等待 | 連續安靜 1.2 秒 | 同上；縮短反應較快，但容易截斷停頓較長的地點句子。 |
| 無聲期限 | 7 秒沒有任何高於 RMS 門檻的區塊 | 同上。曾有很短雜音但未累積 0.25 秒時，可能到 15 秒才結束，並非所有無效音訊都在 7 秒結束。 |
| 單次收音上限 | 15 秒 | `Endpoint` 與後端 ASR WAV 驗證；若要增加必須同步改 API 上限及驗收。 |
| 朗讀後避開回音 | 600 ms | `site/wake-navigation.js`；朗讀中也不收指令。增加可減少尾音干擾，但讓回答開始較慢。 |
| 朗讀逾時 | 20 秒 | 同上；失敗會取消。長路線的朗讀可能超時，需考慮摘要或調整並測試。 |
| 不明確確認 | 再問 1 次 | 同上；仍不明確則取消。 |
| 肯定／否定詞 | 精確白名單 | `confirmationIntent()`；不要改成只要含「對」或「正確」就出發，否則「不對」「正確但是取消」容易誤授權。 |

## 6. 建議校準順序

1. 先確認麥克風、距離、方向與音量，使用相同環境錄正例及負例。正例包含自己的「小蔣」、不同語速與音量；負例包含一般對話、電視聲、近音詞及環境噪音。
2. 固定正式模型、發音檔及 score=1.5，先比較 threshold `0.30 / 0.25 / 0.20 / 0.15`。每組使用同一批音訊；保留未用於調參的測試聲音。
3. 選出門檻候選後，再固定 threshold，比較 score `1.0 / 1.5 / 2.0`。如果更改發音候選，須重跑正負例。
4. 分別記錄正例喚醒率、每小時誤喚醒數、喚醒詞結束至 UI 提示的 p50/p95，以及 KWS CPU/RSS。不要只看幾次成功截圖或只看平均 decode 時間。
5. 最後和 ASR、NX 規劃、TTS 一起測。將完整語音流程與 HTTP／ROS 往返分開記錄；保留急停、否定、歧義和過期確認阻擋測試。

現有合成測試曾同時更改 score／發音候選，部分繁簡字也可能產生相同音訊，不是嚴格單變因實驗，不能推導出「某門檻一定最好」。目前保留正式預設 `threshold=0.25, score=1.5`，真人校準尚未完成。

可重播合成測試（需另行安裝 espeak-ng，這只是測試工具）：

```bash
.venv-asr/bin/python tests/kws-acoustic-probe.py \
  --espeak /usr/bin/espeak-ng --threshold 0.25 --score 1.5 \
  --output /tmp/kws-calibration-025-15
```

此腳本的音訊來源是 eSpeak，不是實際麥克風。正式 CPU KWS 的喚醒不會直接控制實車，仍要經過 ASR、路線驗證與精確語音確認。

## 核對依據

- 本機 sherpa-onnx 1.12.40 `inspect.signature(KeywordSpotter)`。
- 本專案 `start.py` CLI 與數值驗證、`kws_worker.py` KeywordSpotter 建構參數。
- 上游參數方向與每行覆寫格式：[sherpa-onnx Keyword spotting](https://k2-fsa.github.io/sherpa/onnx/kws/index.html)。
