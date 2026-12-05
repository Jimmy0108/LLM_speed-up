# LIMO 車機 v1.1 — T35／Ubuntu 22.04 部署

車機介面與院內導航示範需要 Python 3.8+ 和桌面瀏覽器。Ubuntu 22.04 隨附的 Python 3.10 可使用。
Android Auto 另需安裝 Google Desktop Head Unit（DHU）2.x。

## 1. 解壓縮

把 LIMO_T35_v1.1.zip 下載到 T35，使用檔案管理員完整解壓縮。
不要只拖出 index.html，請保留整個 LIMO_T35_v1.1 資料夾。
建議將資料夾放在主目錄，例如 ~/LIMO_T35_v1.1。

## 2. 第一次啟動

在 LIMO_T35_v1.1 資料夾內按右鍵 →「在終端機開啟」。
執行：

```bash
bash start.sh
```

啟動器會建立只供本機使用的服務，並嘗試開啟預設瀏覽器。
沒有自動開啟時，在 T35 的瀏覽器輸入：

http://127.0.0.1:8765/

終端機請保持開啟。要停止服務，回到該終端機按 Ctrl+C。
本機版本不需要 ChatGPT 登入；不需要網際網路即可顯示車體與導航示範。
Apple／GitHub 外部說明連結需要網際網路。
字型使用 T35 已安裝的系統字型，可能與線上版略有差異。

## 3. 全螢幕車機模式

先停止前一個服務，再執行：

```bash
bash start.sh --kiosk
```

啟動器會優先尋找 Google Chrome／Chromium，再嘗試 Firefox。
若瀏覽器支援，會開啟全螢幕車機視窗。
Alt+F4 可關閉目前視窗；Ctrl+C 可停止服務。
一般瀏覽器模式也可以按 F11 切換全螢幕。
不需要使用 sudo 啟動，也不需要停用瀏覽器沙箱。

## 4. 其他指令

只檢查檔案完整性：

```bash
bash start.sh --check
```

只啟動服務，自己開啟瀏覽器：

```bash
bash start.sh --no-browser
```

若 8765 已被其他程式佔用：

```bash
bash start.sh --port 8766
```

改用 http://127.0.0.1:8766/ 。埠號變更後，瀏覽器會視為另一個來源，日夜設定會分開保存。

同區網的裝置也要使用時，可加上 T35 網卡的 IPv4 位址及子網路前綴。例如 T35 位址為 192.168.0.121、網段為 192.168.0.0/24：

```bash
source /opt/ros/humble/setup.bash
bash start.sh --no-browser --lan 192.168.0.121/24
```

同網段裝置可開啟 http://192.168.0.121:8765/，使用地圖、模擬導航和 ROS 2 文字規劃。T35 本機仍可從 http://127.0.0.1:8765/ 使用語音與 Android Auto。區網文字頁面使用 HTTP，開放給該網段且無登入流程。從手機或其他電腦錄音請依照[語音手冊](docs/VOICE_NAVIGATION.md)使用區網 HTTPS 頁面。T35 IP 變更時，請更新 `--lan` 值和其他裝置的網址。

現行應用層防護、主機盤點及後續隔離規則記在[區網資安與連線驗收](docs/EDGE_SECURITY.md)。
桌面、平板與手機的版面變更及三個引擎的測試範圍見[跨瀏覽器版面修整](docs/RESPONSIVE_UI.md)。

## 5. 首次驗收

- 車體可以拖曳旋轉；滾輪可縮放；立體、車頭、側面、車尾切換正常。
- 點右上角月亮／太陽，確認白天與夜間顯示。
- 切換 B1、1F、2F，確認每層的平面圖和常用目的地。三層共有 33 個可選地點，直接點房間或輸入樓層、名稱即可預覽路線。房間路線停在入口，樓梯入口也可選為目的地，跨樓層仍使用電梯。
- 按地圖上的 +／− 調整倍率，每次變動 0.4×，最小可到 0.4×。車輛所在樓層以車輛圖標為縮放基準。「目前位置」會將車輛移到地圖視窗中央。
- 選護理站 A 或藥局，確認路線順序已顯示。按「確認並開始導航」後，檢查車輛圖標在轉彎時朝向下一段走廊。
- 地圖上方按「文字規劃」，可手動輸入，也可從輸入框下方切換樓層、依序點選「藥局」、「護理站 A」加入句子。按「送出規劃」後，確認路線卡依序列出兩個地點，再按「確認並開始導航」。
- 從 1F 選 B1 後勤收發站，確認順序包含前往電梯、等待、搭乘及抵達樓層後前往目的地。操作列上方的「電梯等候」獨立顯示預估等待（預設 12 秒），到達電梯才開始倒數。進入電梯後切換為「電梯搭乘」與搭乘倒數（每層預設 6 秒）。暫停或急停會停止計時，抵達時地圖會切到新樓層。
- 模擬行駛時，按路線卡的「更新任務」，取消勾選要移除的地點並新增目的地。回來的候選計畫會先驗證，等目前路段完成後才會交接。
- 開啟 CarPlay 和 Android Auto 頁面，確認底部急停與返回導航仍可操作。寬螢幕會同時保留左側車況。
- 在短螢幕上確認可捲動到任務卡，並驗證地圖搜尋結果、路線卡、縮放按鈕和底部操作列各自可用。
- 此處急停只停止示範動畫，不是實車的硬體緊急停止。

瀏覽器有 WebGL 時使用 GPU 3D；沒有時會自動使用 Canvas 軟體繪製。
不需要手動改啟動參數。如果效能不順，先以一般視窗測試、檢查硬體加速與 T35 系統負載。
目前未在你的 T35 硬體上量測 FPS。

可執行以下指令驗證接收端啟停、異常退出與重試。環境有 Chrome 或 Chromium 且可監聽本機 TCP 時，測試也會檢查 1280×720、800×480、320×568 下的版面與操作流程。瀏覽器驗收使用替身 Android Auto 接收端。先載入 ROS 2 環境可一併執行 topic 往返測試。已安裝 Node.js 時，也可執行路線、標記轉向、電梯與地點順序的單元測試。

```bash
python3 -B -m unittest discover -s tests -v
node --test tests/*.test.mjs
```

## 6. 與 ROS 2／實車的關係

目前 B1、1F、2F 地圖、車輛位置、電梯時間、電量及感測器均為示範資料。動畫的行駛時間縮短為估計行駛時間的五分之一，電梯倒數使用正常秒數。

**文字規劃**從瀏覽器呼叫本機 `POST /api/navigation/plan`。預設由 Python ROS 2 節點發送請求 topic，並訂閱回覆 topic。直接點地圖房間仍可使用本機示範規劃。

在 T35 啟動 ROS 2 文字規劃：

```bash
source /opt/ros/humble/setup.bash
bash start.sh
```

T35 已與對方的 ROS 2 規劃節點實測接通。預設請求 topic 是 `/ornith/nav/request`，回覆 topic 是 `/ornith/nav/response`，兩者都使用 `std_msgs/msg/String`。請求直接送出使用者輸入的文字，回覆收到下列 JSON 欄位及其他對端統計：

```json
{
  "input": "我要先去藥局，再去護理站 A",
  "request_id": "由對端產生的識別碼",
  "success": true,
  "truncated": false,
  "places": ["藥局", "護理站 a"]
}
```

車機用回覆中的 `input` 配對請求，一次送出一筆。車機依序把 `places` 的名稱或代碼對應到 `site/navigation.js` 的 `places`。同名地點請附樓層，例如「B1 樓梯」。使用者確認後才執行本機模擬。

勾選「同一句文字沿用上次回覆」時，車機會沿用本機記憶體中的成功回覆與原 `request_id`，不再發送 ROS 2。取消勾選會重新請求。快取保留最近使用的 32 筆結果，服務重啟後會清空。

路線卡的「網頁端到端」含本機 HTTP 與取得回覆的時間。「ROS 2 往返」從發布請求 topic 計到本機收到完整回覆，包含對方規劃時間。沿用時另標示原始 ROS 2 往返，當次只有本機回覆。

另已確認 `192.168.0.146:9000` 可用 TCP 收送以換行結尾的規劃文字。車機實際採用 ROS 2 topic 與對方通訊。若需更換 topic，可使用 `--ros-request-topic` 和 `--ros-reply-topic`。自訂接收端若支援自帶 `request_id` 的 JSON，可另選 `--ros-protocol correlated`。舊 UDP 模式可用 `--planner udp` 切換。實車啟動、急停與進度回報仍待接線。

### 語音導航輸入

車機支援本機語音轉文字和行駛中指令預覽。模型準備、使用方式與確認規則見 [T35 本機語音辨識與任務更新](docs/VOICE_NAVIGATION.md)。

### 模擬中的背景重新規劃

程式入口、狀態、交接判斷與延伸方式見 [模擬導航邏輯與延伸手冊](docs/NAVIGATION_LOGIC.md)。

- **指令與候選驗證**：任務更新從既有地點清單選擇。ROS 2 回覆須涵蓋當次請求的所有地點，每站一次。已完成的站點會從交接時的計畫移除。
- **計畫版本與交接**：原計畫與候選計畫分開。最新更新才能交接，舊回覆會被捨棄。當前取消的路段可走完作為過渡，後續已取消的路段不能開始。交接只在路段終點或電梯抵達後進行，以當時的模擬位置重算走廊路線。
- **備用與停等**：對方逾時、回覆不合法或新順序無法接續時，使用更新表單中的地點順序，由本機依當下位置重算。新計畫與備用順序均不可達時，車輛停在交接點。暫停或模擬急停期間禁止切換。

這套驗證只使用既有的模擬走廊圖。Nav2、Costmap、真實障礙物與定位監控、硬體安全層均屬實車設計。首次文字規劃仍走原本的一次 HTTP／ROS 2 往返，背景更新只在行駛中的使用者操作觸發。

## 7. 真正的 iPhone／CarPlay

目前只有 CarPlay 入口和連線需求頁，尚未具備接收器、配對、投影或裝置偵測功能。
將 iPhone 直接插入 T35，不會因為執行本包就出現 CarPlay。

實作路線是：T35 原生 Linux 接收端 + 相容的 CarPlay／MFi 驗證硬體 + iPhone。
需先在 T35 驗證畫面、觸控、音訊、麥克風及斷線重連，再整合進車機。
LIVI 可作研究參考；其支援宣稱不代表已通過你的 Ubuntu 22.04／T35 實機驗證，也不代表本包具備 Apple 認證。
不要假設所有標示 CarPlay 的 USB 轉接器都能讓 Ubuntu 成為接收端。
手機地圖也不會自動變成機器人的院內導航目標。

參考：
- https://developer.apple.com/carplay/
- https://mfi.apple.com/en/how-it-works.html
- https://github.com/f-io/LIVI

## 8. Android Auto USB 連線

LIMO 從底部 **Android Auto** 入口啟動 Google DHU 的原生投影視窗。這個版本採用 DHU 2.x 的 USB 配件模式（AOA）。

本次 T35 已直接安裝 **DHU 2.1-linux**，包含私有目錄中的執行期函式庫。可跳到第 3 步使用。實際安裝、套件版本與檢查結果見 [語音與 DHU 安裝紀錄](docs/VOICE_DHU_INSTALL_LOG.md)。

1. 其他主機可從 Google 的 Linux 套件單獨安裝 DHU，也可用 Android Studio **SDK Manager → SDK Tools** 取得 **Android Auto Desktop Head Unit Emulator** 2.x。
2. 若使用 SDK Manager，保留 DHU 檔案與同目錄的 libusb，並依 Google 的 Linux 說明準備 `libc++1` 與 `libc++abi1`。在一般 SDK 位置可執行：

   ```bash
   chmod +x "$HOME/Android/Sdk/extras/google/auto/desktop-head-unit"
   ```

3. 從 T35 的圖形桌面執行 `bash start.sh`。啟動器依序搜尋 `ANDROID_HOME`、`ANDROID_SDK_ROOT` 和 `~/Android/Sdk` 下的 DHU。若 SDK 裝在其他位置，可直接指定執行檔：

   ```bash
   bash start.sh --android-auto-dhu "/完整路徑/extras/google/auto/desktop-head-unit"
   ```

4. 解鎖 Android 手機，用支援資料傳輸的 USB 線接上 T35。在 LIMO 開啟 **Android Auto → 啟動接收端**，並在手機上完成首次連線授權。投影和觸控操作在 DHU 視窗中，可用 Alt+Tab 切回 LIMO。
5. 要斷線時，關閉 DHU 視窗或在 LIMO 選 **停止接收端**。重新插線後可再次啟動。關閉 LIMO 啟動器也會停止其啟動的 DHU。

執行 `bash start.sh --check` 可確認啟動器是否找到 DHU。若接收端提前退出，查看啟動 LIMO 的終端機，確認 USB 資料線、手機授權和目前登入使用者的 USB 裝置權限。「接收端執行中」只表示 DHU 程序正在執行。投影是否成功由原生視窗確認。

上機驗收時，請實際確認首次授權、投影畫面、觸控、音訊、拔線後重連，以及切回 LIMO 後模擬急停的操作。院內導航和手機投影各自執行。

[Google DHU 安裝與 USB 使用說明](https://developer.android.com/training/cars/testing/dhu)

## 9. 常見問題

「找不到 Python 3」：執行 `sudo apt update`，再執行 `sudo apt install python3`。
「Permission denied」：使用 `bash start.sh`，不依賴解壓縮後是否保留執行權限。
「找不到檔案」：確認終端機位於解壓後的 LIMO_T35_v1.1 資料夾，且旁邊有 site 資料夾。
「空白頁」：使用 http://127.0.0.1:8765/，不要用 file:// 直接開 index.html；查看啟動終端機是否有錯誤。
「瀏覽器沒有開啟」：在 T35 圖形桌面啟動，或手動把終端機列出的網址貼到瀏覽器。
「關閉終端機後無法使用」：本機服務跟著停止，重新執行 start.sh 即可。
「換另一台電腦打不開 127.0.0.1」：請以 `--lan` 啟動，並在另一台電腦輸入 T35 的區網 IP。

## 10. 檔案

- start.sh：Linux 啟動腳本。
- start.py：Python 啟動器，預設監聽 127.0.0.1，可選擇開啟 T35 區網位址。
- ros_planner.py：ROS 2 規劃請求、回覆訂閱與識別碼配對。
- site/：完整車機頁面、程式及資源。
- tests/：接收端與瀏覽器驗收測試。
- THIRD_PARTY_LICENSES.txt：Three.js 授權。
- SHA256SUMS：檔案校驗值。

版本：UI v1.1；2026-12-01 匯出。

## 10. 小蔣語音喚醒（2026-12-05）

待命畫面可明確啟用「小蔣」KWS 喚醒；先說喚醒詞，等提示後說導航地點，系統取得規劃後會朗讀順序並要求肯定／否定。明確確認才開始模擬導航。一般點擊、聚焦與手動打字不直接取消收音；關閉原文字規劃窗口才取消該次填字。打字後保留手動內容並另列辨識結果。急停、鎖定、切背景仍停止流程，舊確認不可替手動改過的路線出發。KWS 模型安裝、目前測試限制及底層調度見 [KWS 導航手冊](docs/KWS_NAVIGATION.md)；新機完整步驟見 [從零部署](DEPLOY_FROM_SCRATCH.md)。
