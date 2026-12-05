# LIMO T35 從新機器重新部署

本手冊以已驗收環境為基準：**Ubuntu 22.04 LTS x86_64、Python 3.10、ROS 2 Humble、T35/Intel Iris Xe**。部署後的地圖、定位、路徑行駛、電梯與急停仍是軟體模擬，不會控制實車。若新機不是 Ubuntu 22.04 x86_64，先完成基本 UI/ROS 部署，再按硬體章節調整；Breeze GPU 推論不保證可直接套用至非 Intel GPU。

快速入口：

- 只啟動模擬 UI：完成第 1–3 節即可。
- 接 ROS 2 規劃端：再完成第 4 節。
- 啟用語音辨識：再完成第 5–6 節（需下載約 2.9 GiB 原始模型，匯出約 1.5 GiB OpenVINO 模型）。
- 讓手機等區網裝置錄音：再完成第 7 節（需要 HTTPS 憑證並在用戶端信任本機 CA）。
- Android Auto DHU 是桌面測試工具，非基本導航必需；步驟見第 8 節。

## 1. 安裝 Ubuntu 基本套件

使用 Ubuntu Desktop 22.04 LTS 64 位元。登入一般桌面使用者（不要以 root 執行車機服務），連上網路後：

```bash
sudo apt update
sudo apt install -y git curl ca-certificates python3 python3-venv python3-pip \
  build-essential libglib2.0-0 libgomp1 openssl
uname -m
python3 --version
```

`uname -m` 預期是 `x86_64`，Python 預期為 3.10。若只想先看模擬 UI，可用 Ubuntu 套件庫提供的 Chromium/Chrome，或其他支援 WebGL 的桌面瀏覽器；OpenVINO、ASR 模型和 ROS 2 可稍後安裝。

## 2. 取得完整歸檔

此公開 repository 可用 HTTPS clone，不需要舊電腦上的 SSH 私鑰：

```bash
git clone https://github.com/Jimmy0108/LLM_speed-up.git
cd LLM_speed-up/12_LIMO_T35_KWS_Voice_20261205
```

確認程式及文件未損毀：

```bash
sha256sum -c SHA256SUMS
bash start.sh --check
```

應看到完整性檢查 `OK`。若已安裝 DHU，啟動器會另外回報是否找到 DHU；未安裝不會阻止模擬 UI 或導航。

## 3. 先啟動模擬 UI

本機模擬 UI 不需要 ROS 2、ASR 模型、TLS 憑證或 Android DHU：

```bash
bash start.sh
```

若瀏覽器未自動開啟，在同一台機器前往 `http://127.0.0.1:8765/`。停止服務請回到終端機按 `Ctrl+C`。不需要 `sudo`、不需要關閉瀏覽器沙箱。

驗收：切換 B1/1F/2F、搜尋與點選地點、開啟路線卡並開始模擬導航。此時文字規劃若沒有 ROS 2 對端可能無回覆，直接地圖選點仍可展示本機模擬路線。

## 4. 安裝 ROS 2 並連接規劃端

本專案的已驗收組合是 T35/Ubuntu 22.04 使用 ROS 2 Humble，對端曾以 Jazzy 提供規劃 topic。Humble 與 Jazzy 必須透過 ROS 2 DDS 網路互通；只有 TCP 9000 通不代表 topic 可用。實際網路需讓雙方 ROS 2 domain、DDS discovery/資料流與防火牆規則相符。

依 [ROS 2 Humble 官方 Ubuntu 安裝文件](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debians.html)設定 ROS apt repository，然後安裝 ROS base：

```bash
sudo apt update
sudo apt install -y ros-humble-ros-base
```

每個要啟動車機或執行 `ros2` 指令的終端機都要先載入：

```bash
source /opt/ros/humble/setup.bash
```

讓網頁與對端 topic 接通前，向系統管理者確認並設定**與對端相同**的 `ROS_DOMAIN_ID`、RMW/DDS 設定、網卡與防火牆。一般連線不要設定 `ROS_LOCALHOST_ONLY=1`，否則會隔離遠端 DDS 節點。`ROS_LOCALHOST_ONLY=1` 只適合本機單元測試。

確認預設 topic 和型別：

```bash
ros2 topic list | grep '/ornith/nav/'
ros2 topic info /ornith/nav/request
ros2 topic info /ornith/nav/response
```

預設請求與回覆是 `/ornith/nav/request` 和 `/ornith/nav/response`，型別皆為 `std_msgs/msg/String`。需使用對端實際 topic 時，可在啟動時指定：

```bash
bash start.sh --no-browser \
  --ros-request-topic /ornith/nav/request \
  --ros-reply-topic /ornith/nav/response
```

正常啟動網頁：

```bash
source /opt/ros/humble/setup.bash
bash start.sh
```

若 topic 名稱不同，請先和 ROS 2 對端協調，不要只依舊 UDP/TCP 測試推定已連通。文字規劃送出後會先顯示對端回傳順序；使用者確認後才開始模擬導航。重複使用快取請求時不會重新發布 ROS 請求。

## 5. 安裝語音辨識環境與模型

此步驟為選用。它會使用獨立 `.venv-asr/`，不將 OpenVINO/Transformers 套件裝進 ROS 2 的系統 Python。預估至少保留 6 GiB 可用磁碟空間；下載來源模型、匯出產物和快取期間會同時佔用空間。

### 5.1 建立虛擬環境

```bash
python3 -m venv .venv-asr
.venv-asr/bin/pip install --upgrade pip
.venv-asr/bin/pip install 'torch==2.8.0+cpu' 'torchaudio==2.8.0+cpu' \
  --index-url https://download.pytorch.org/whl/cpu
.venv-asr/bin/pip install -r requirements-asr.txt
.venv-asr/bin/pip install 'huggingface_hub==0.36.2'
```

`requirements-asr.txt` 固定 Optimum Intel、OpenVINO GenAI、NNCF、VAD、地名相似比對與拼音套件版本。09 快照另有當次環境版本紀錄可供核對。

### 5.2 下載固定版本的 Breeze ASR 25

模型來源與已驗收版本為 MediaTek-Research/Breeze-ASR-25 commit `cffe7ccb404d025296a00758d0a33468bec3a9d0`。來源約 2.9 GiB；使用固定 commit 可避免日後模型倉庫更新造成結果不同。

```bash
mkdir -p models/breeze-asr-25-hf
.venv-asr/bin/hf download MediaTek-Research/Breeze-ASR-25 \
  --revision cffe7ccb404d025296a00758d0a33468bec3a9d0 \
  --local-dir models/breeze-asr-25-hf
```

下載命令和 Hugging Face Hub CLI 用法可參考[官方文件](https://huggingface.co/docs/huggingface_hub/guides/cli)。

### 5.3 匯出 OpenVINO INT8

在專案根目錄執行；匯出程式以 BF16 低記憶體載入來源模型，將權重量化為 INT8，並產生 encoder、decoder、tokenizer 和 detokenizer IR：

```bash
.venv-asr/bin/python export_breeze_asr.py \
  --model models/breeze-asr-25-hf \
  --output models/breeze-asr-25-int8
```

匯出期間請接上電源、保留足夠 RAM 和至少約 6 GiB 磁碟空間。原始 HF 模型必須先完整下載；完成後確認下列 8 個檔案存在且非空：

```bash
for name in encoder_model decoder_model tokenizer detokenizer; do
  test -s "models/breeze-asr-25-int8/openvino_${name}.xml" || exit 1
  test -s "models/breeze-asr-25-int8/openvino_${name}.bin" || exit 1
done
```

## 6. OpenVINO GPU 驅動與語音驗收

如果新機有 Intel Iris Xe/相容 Intel GPU 並希望使用 GPU，依 [Intel/OpenVINO GPU 設定文件](https://docs.openvino.ai/2025/get-started/install-openvino/configurations/configurations-intel-gpu.html)安裝與該機硬體相符的 Intel 圖形驅動及 OpenCL/Level Zero 執行期。Ubuntu 22.04 常用套件如下；安裝前應先依官方文件設定 Intel graphics apt repository：

```bash
sudo apt install -y ocl-icd-libopencl1 intel-opencl-icd \
  intel-level-zero-gpu level-zero
sudo usermod -a -G render "$USER"
```

登出再登入，讓 `render` 群組生效。檢查 GPU 能否被 OpenVINO 看見：

```bash
.venv-asr/bin/python -c 'import openvino as ov; print(ov.Core().available_devices)'
```

清單應包含 `GPU` 才使用 GPU。沒有相容 Intel GPU 或驅動未就緒時，用 CPU 可先完成部署，但延遲與 T35 的 Iris Xe 量測不可相比：

```bash
source /opt/ros/humble/setup.bash
bash start.sh --asr-device CPU
```

Intel GPU 可用時改成：

```bash
source /opt/ros/humble/setup.bash
bash start.sh --asr-device GPU
```

按「文字規劃」中的麥克風，允許瀏覽器錄音；先檢查暫定字幕，再結束錄音、核對最終文字與地點校正。ASR 結果仍由使用者確認，才送出導航規劃。T35 上已知數據為約 5.35 秒合成語音、冷啟動約 29 秒（含載入/編譯），暖機 API 約 5.73 秒、Chrome 約 3.94 秒；新硬體必須重新量測，不能以這些數據保證其延遲。

## 7. 重新建立區網 HTTPS 與手機錄音

**本機 loopback `127.0.0.1:8765` 可先測 UI/麥克風。** 區網手機瀏覽器通常需要 HTTPS 才會授權麥克風。每台新主機應建立自己的 CA/伺服器憑證，不要把舊機私鑰或任何私鑰提交至 GitHub。

先取得新機的固定 IP 和 CIDR，例如 `192.168.0.121/24`。將下列 `T35_IP` 換成該主機的實際 IPv4：

```bash
T35_IP=192.168.0.121
TLS_DIR="$HOME/.config/limo/lan-tls"
umask 077
mkdir -p "$TLS_DIR"
openssl genrsa -out "$TLS_DIR/ca.key" 3072
openssl req -x509 -new -sha256 -days 1095 \
  -key "$TLS_DIR/ca.key" -out "$TLS_DIR/ca.crt" \
  -subj '/CN=T35 LIMO Local CA' \
  -addext 'basicConstraints=critical,CA:TRUE' \
  -addext 'keyUsage=critical,keyCertSign,cRLSign'
openssl genrsa -out "$TLS_DIR/server.key" 2048
openssl req -new -key "$TLS_DIR/server.key" -out "$TLS_DIR/server.csr" \
  -subj "/CN=$T35_IP"
printf 'subjectAltName=IP:%s\nextendedKeyUsage=serverAuth\nkeyUsage=critical,digitalSignature,keyEncipherment\n' \
  "$T35_IP" > "$TLS_DIR/server.ext"
openssl x509 -req -in "$TLS_DIR/server.csr" \
  -CA "$TLS_DIR/ca.crt" -CAkey "$TLS_DIR/ca.key" -CAcreateserial \
  -out "$TLS_DIR/server.crt" -days 365 -sha256 -extfile "$TLS_DIR/server.ext"
cp "$TLS_DIR/ca.crt" "$TLS_DIR/T35-LIMO-CA.cer"
chmod 600 "$TLS_DIR"/*.key "$TLS_DIR"/*.csr "$TLS_DIR"/*.crt "$TLS_DIR"/*.cer
```

`server.ext` 只包含伺服器憑證的公開擴充設定。將 `T35_IP`、網段 CIDR 和 ROS/DDS 防火牆規則換成現場值；不要將網頁直接暴露至公網。`--lan` 會在區網介面同時開 TCP 8765（未加密 HTTP）和 TCP 8443（HTTPS），並保留 loopback 8765。若用戶端都改用 HTTPS，建議在主機防火牆拒絕區網對 8765 的存取，只允許可信任用戶端到 8443。另按該場域 ROS 2 DDS 設定協調 discovery 與資料流；TCP 9000 是舊文字橋接測試，不是目前網頁到 ROS 2 的預設通訊方式。

啟動 loopback 與區網 HTTP/HTTPS 服務：

```bash
source /opt/ros/humble/setup.bash
bash start.sh --no-browser --lan "$T35_IP/24" \
  --lan-tls-cert "$TLS_DIR/server.crt" \
  --lan-tls-key "$TLS_DIR/server.key"
```

如網段不是 `/24`，必須將 `/24` 改為該網卡實際 prefix。T35 本機開 `http://127.0.0.1:8765/`，手機或電腦開 `https://<T35_IP>:8443/`。把公開憑證 `T35-LIMO-CA.cer` 安全傳給需使用語音的裝置，安裝並明確信任該 CA；iOS 還需在憑證信任設定啟用完整信任。伺服器憑證綁定 IP，IP 改變時重新簽發 server certificate，並更新網址。CA 私鑰不得傳至用戶端。

從同一台 T35 的另一個終端確認服務：

```bash
ss -ltn '( sport = :8765 or sport = :8443 )'
curl --cacert "$TLS_DIR/ca.crt" "https://$T35_IP:8443/api/speech"
```

TLS、Host/Origin、同子網檢查與 systemd 限制的詳細範圍見 [區網資安文件](docs/EDGE_SECURITY.md)。第一次部署先以前景終端運作並驗收；確認 IP、ROS/DDS、用戶端憑證及服務啟停後，再將已驗收的啟動指令設為 user systemd unit，並套用資安文件列出的 hardening drop-in。不要複製含舊 IP 的指令後直接上線。

## 8. 可選：Android Auto DHU

只有要在桌面測試 Android Auto 接收端時才需要 DHU。依 [Google 官方 DHU 文件](https://developer.android.com/training/cars/testing/dhu)在 Android Studio → SDK Manager → SDK Tools 安裝 Android Auto Desktop Head Unit Emulator。Linux 需 GLIBC 2.32 以上並安裝 `libc++1`、`libc++abi1`：

```bash
sudo apt install -y libc++1 libc++abi1
chmod +x "$HOME/Android/Sdk/extras/google/auto/desktop-head-unit"
bash start.sh --check
```

若 SDK 裝在其他位置，設定 `ANDROID_HOME` 或 `ANDROID_SDK_ROOT`，或啟動時加 `--android-auto-dhu /完整路徑/desktop-head-unit`。T35 圖形桌面按底部 Android Auto，再以 USB 資料線接已解鎖且已啟用 Android Auto 開發者模式的手機；首次連線須在手機授權。DHU 程序可啟動不等於手機投影已驗收。

CarPlay 目前只有說明頁，未實作 CarPlay 接收端或 iPhone 投影。不要把此頁當成已完成配對功能。

## 9. 部署後測試

完成基本部署後：

```bash
bash start.sh --check
source /opt/ros/humble/setup.bash
python3 -B -m unittest discover -s tests -v
```

若已裝 Node.js 18 或更新版本，再跑前端單元測試：

```bash
node --test tests/*.test.mjs
```

測試結束後，按第 3、4、6、7 節逐項確認 UI、ROS topic、ASR、HTTPS。ROS 2 對端必須在線才能驗收端到端文字規劃；這些軟體測試和模擬不構成實車安全或硬體急停驗收。

## 官方安裝參考

- [ROS 2 Humble：Ubuntu Debian 安裝](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debians.html)
- [OpenVINO：Intel GPU 執行期設定](https://docs.openvino.ai/2025/get-started/install-openvino/configurations/configurations-intel-gpu.html)
- [Breeze ASR 25 固定模型版本](https://huggingface.co/MediaTek-Research/Breeze-ASR-25/tree/cffe7ccb404d025296a00758d0a33468bec3a9d0)
- [Hugging Face Hub CLI 下載文件](https://huggingface.co/docs/huggingface_hub/guides/cli)
- [Optimum Intel OpenVINO 匯出](https://huggingface.co/docs/optimum-intel/en/openvino/export)
- [Android Auto DHU 安裝與執行](https://developer.android.com/training/cars/testing/dhu)

## 10. 2026-12-05 新增：小蔣 KWS 喚醒與語音確認

完成本手冊的 ASR 模型與 `.venv-asr` 安裝後，執行 `bash scripts/setup_kws.sh`，再啟動 `bash start.sh`，於待命畫面按「啟用『小蔣』喚醒」。喚醒、地點收音、ROS 規劃、朗讀順序、肯否確認與調度細節見 [KWS 導航手冊](docs/KWS_NAVIGATION.md)。瀏覽器需有中文朗讀支援。預設門檻仍須以現場真人校準；本次沒有完成真人端到端驗收。
