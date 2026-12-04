# LIMO T35 07–11 完整快照歸檔

此資料夾集中保存 2026-12-02 至 2026-12-04 的五份 LIMO T35 快照。每個版本目錄都保留當時完整程式、文件、測試、數據及 `SHA256SUMS`，不是只包含差異的 patch；請選定單一版本閱讀、執行與驗證，不要把不同快照的檔案混用。

| 版本 | 日期 | 重點 | 適合查看 |
|---|---|---|---|
| [07 — 基準 UI 與初始整合](07_LIMO_T35_UI_20261202/README.md) | 2026-12-02 | T35 模擬座艙、路徑規劃 UI、ROS 2 文字規劃接點與初始量測 | 基準操作與規劃延遲 |
| [08 — 動態重規劃](08_LIMO_T35_Dynamic_Replanning_20261203/README.md) | 2026-12-03 | 模擬行駛期間新增/取消任務、候選計畫與安全交接 | 動態規劃流程及小樣本前後測 |
| [09 — 語音與 DHU](09_LIMO_T35_Voice_DHU_20261203/README.md) | 2026-12-03 | Breeze ASR 語音導航、任務確認、Android Auto DHU 安裝紀錄 | 語音整合及 DHU 設定 |
| [10 — Edge 資安與響應式 UI](10_LIMO_T35_Edge_Security_Responsive_UI_20261203/README.md) | 2026-12-03 | 區網 HTTPS、Host/Origin 檢查、資源限制、systemd 與跨瀏覽器版面 | 資安設計與瀏覽器驗收紀錄 |
| [11 — 目前版資安與響應式 UI](11_LIMO_T35_Current_Security_Responsive_20261204/README.md) | 2026-12-04 | 語音、區網 HTTPS、資安加固、ROS 2/LLM 連線與跨瀏覽器版面 | 最新文件及整合狀態 |

## UI 執行畫面快照

各版畫面由該版本的 `site/` 使用 Chromium 桌面瀏覽器（1440×960）載入後擷取。車輛、地圖與狀態皆為 UI 模擬資料，不是實車運行照片或安全驗證結果。

| 版本 | 畫面 |
|---|---|
| 07 | ![07 基準 UI](screenshots/07_LIMO_T35_UI_20261202.png) |
| 08 | ![08 動態重規劃 UI](screenshots/08_LIMO_T35_Dynamic_Replanning_20261203.png) |
| 09 | ![09 語音導航 UI](screenshots/09_LIMO_T35_Voice_DHU_20261203.png) |
| 10 | ![10 資安響應式 UI](screenshots/10_LIMO_T35_Edge_Security_Responsive_UI_20261203.png) |
| 11 | ![11 目前版 UI](screenshots/11_LIMO_T35_Current_Security_Responsive_20261204.png) |

快照雜湊列於本目錄的 [`SHA256SUMS`](SHA256SUMS)。

## 功能操作快照與測試結果

以下直接展示 `screenshots/features/` 中的功能操作畫面；各圖的完整操作方式、測試結果與實測界線見 [功能快照與測試紀錄](FEATURE_SNAPSHOTS.md)。畫面來自 11 號目前版 UI，除手機響應式畫面（390×844）外，均為 Chromium 1440×960。導航位置、路線、電梯、車輛及急停皆為模擬，不代表實車或外部 ROS 2、ASR、Android Auto/CarPlay 已完成驗收。

| 跨樓層導航與電梯等候估時 | 文字多站路線與出發確認 | 語音任務文字待檢視 |
|---|---|---|
| ![跨樓層導航與電梯等候估時](screenshots/features/02-navigation-cross-floor-elevator-wait.png) | ![文字多站路線與出發確認](screenshots/features/03-text-route-multi-stop-confirmation.png) | ![語音任務文字待檢視](screenshots/features/04-voice-task-transcript-awaiting-review.png) |

| 語意解析結果供使用者確認 | 動態重規劃候選計畫 | Android Auto 接收端狀態 |
|---|---|---|
| ![語意解析結果供使用者確認](screenshots/features/05-voice-task-reviewed-before-apply.png) | ![動態重規劃候選計畫](screenshots/features/06-dynamic-replanning-validated-candidate.png) | ![Android Auto 接收端狀態](screenshots/features/07-android-auto-receiver-panel.png) |

| CarPlay 連線頁 | 緊急停止模擬狀態 | 390×844 手機版語音任務對話框 |
|---|---|---|
| ![CarPlay 連線頁](screenshots/features/08-carplay-integration-panel.png) | ![緊急停止模擬狀態](screenshots/features/09-emergency-stop-simulation.png) | ![390×844 手機版語音任務對話框](screenshots/features/10-mobile-voice-task-dialog-390x844.png) |

## 版本與量測注意事項

- 07–09 展示的路線、樓層、行駛動畫和急停均為模擬；急停不是實車硬體安全功能。07 的瀏覽器時間只量到使用者確認前，不包含導航動畫或實際行駛。
- 08 的前後測樣本數小、外部負載未受控；平均值變化不能視為已證明的效能提升。參考該版 README 與逐筆 CSV。
- 09–11 的語音延遲來自合成音訊測試，不足以代表真人、車內噪音或不同口音下的辨識品質。DHU 可啟動不等於手機投影、觸控、音訊及重連均已現場驗收。
- 10 與 11 的應用程式內容高度重疊；兩個日期目錄仍各自保留，因為它們記錄不同日期的歸檔與驗收文件。11 是較新的文件快照，不代表其中所有項目都已完成實車或雙端驗收。
- HTTPS 憑證、CA/TLS 私鑰、GitHub 金鑰、模型權重、虛擬環境及原始錄音等敏感或大型執行資料不納入歸檔。各版本 README 與資安文件列出更完整範圍。

## 選用與校驗

依上表選定一個版本後，從該目錄的 `README_T35.md` 查看啟動和部署方式；不要從此總覽目錄直接執行程式。每一份 `SHA256SUMS` 都是針對其快照內檔案的清單，請在對應的版本目錄執行：

```bash
sha256sum -c SHA256SUMS
```

完整 repository 索引與 07–11 的量測摘要見 [根目錄 README](../README.md)。
## 電腦還原前檢查

程式、文件與快照已在 GitHub；本機模型權重、虛擬環境、TLS 私鑰及 SSH 私鑰不在 repo。還原前需另行安全備份的清單和 ASR 模型 SHA-256 見 [還原前盤點](RESTORE_PRECHECK_20261204.md)。
