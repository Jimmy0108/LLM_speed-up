# LIMO T35 區網資安與跨瀏覽器版面歸檔

2026-12-03。此快照包含 T35 模擬座艙、ROS 2 文字規劃、Breeze ASR、區網 HTTPS 與版面修正，延續 09 的語音與 Android Auto 歸檔。

| 資料 | 內容 |
|---|---|
| [區網資安與連線驗收](docs/EDGE_SECURITY.md) | 現行監聽、HTTPS 憑證、Host 和 Origin 檢查、資源限額、systemd 設定、測試數據及待管理者與對端配合的項目 |
| [跨瀏覽器版面修整](docs/RESPONSIVE_UI.md) | CSS、可視區域與畫布修正，以及 Chrome、Firefox、WebKitGTK 的 10 種尺寸結果 |
| [部署](README_T35.md) | 專案啟動、區網位址、文字規劃與導航模擬 |
| [語音](docs/VOICE_NAVIGATION.md) | 安裝、區網 CA 信任設定、錄音與標點校正 |
| [檔案校驗](SHA256SUMS) | 本快照的 SHA-256 清單 |

此快照不含 CA 或 TLS 私鑰、憑證實體、GitHub 金鑰、ASR 權重、虛擬環境和原始試錄音訊。主機防火牆與雙端 SROS2 的狀態以資安紀錄為準。

> UI 執行畫面快照：[查看此版本畫面](../screenshots/10_LIMO_T35_Edge_Security_Responsive_UI_20261203.png)（1440×960 Chromium 模擬畫面，非實車照片）。
