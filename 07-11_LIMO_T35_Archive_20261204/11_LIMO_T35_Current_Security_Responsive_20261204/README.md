# LIMO T35 目前版歸檔

2026-12-04。此快照收錄目前 T35 模擬導航座艙、ROS 2 文字規劃、Breeze ASR 語音操作、區網 HTTPS、資安加固與跨瀏覽器版面修正。

| 文件 | 說明 |
|---|---|
| [資安與連線驗收](docs/EDGE_SECURITY.md) | 監聽服務、區網網頁與語音、HTTPS 憑證、應用層限制、systemd 設定、ROS 2/LLM 連線驗收與待雙端配合事項 |
| [跨瀏覽器版面修整](docs/RESPONSIVE_UI.md) | 手機、平板、車機和桌面版面修正及 Chromium、Firefox、WebKitGTK 驗收 |
| [部署手冊](README_T35.md) | T35 日常啟動、區網使用和導航模擬 |
| [新機從零部署](DEPLOY_FROM_SCRATCH.md) | Ubuntu、ROS 2、Breeze ASR、HTTPS 與可選 DHU 的新機安裝順序 |
| [語音手冊](docs/VOICE_NAVIGATION.md) | Breeze ASR、區網 HTTPS 錄音、地點校正及導航確認 |
| [導航邏輯](docs/NAVIGATION_LOGIC.md) | ROS 2 規劃、路段交接、備用順序和延伸方式 |
| [安裝與測試紀錄](docs/VOICE_DHU_INSTALL_LOG.md) | 語音環境及 Android Auto DHU 設定紀錄 |
| [SHA-256 校驗](SHA256SUMS) | 此快照內全部程式及文件校驗值 |

不含 HTTPS CA/TLS 私鑰及憑證、GitHub SSH 金鑰、語音模型權重、虛擬環境和原始錄音。

> UI 執行畫面快照：[查看此版本畫面](../screenshots/11_LIMO_T35_Current_Security_Responsive_20261204.png)（1440×960 Chromium 模擬畫面，非實車照片）。
