# 功能操作快照與測試紀錄

整理日期：2026-12-04。以下快照取自 11 號目前版 UI，以 Chromium 透過本機服務實際操作介面後擷取。除手機響應式畫面為 390×844 外，其餘功能快照為 1440×960。所有導航位置、車速及電梯行為均屬模擬。

## 操作畫面

| 快照 | 測試情境與畫面內容 | 驗證結果與界線 |
|---|---|---|
| [跨樓層導航與電梯等候估時](screenshots/features/02-navigation-cross-floor-elevator-wait.png) | 從 1F 選 B1 地點，預覽樓層路段、電梯等候、搭乘及目的地順序 | 通過：顯示預估等候 12 秒及確認按鈕。是模擬路線估時，不是實際電梯量測。 |
| [文字多站路線與出發確認](screenshots/features/03-text-route-multi-stop-confirmation.png) | 輸入先去藥局、再去檢驗中心，畫面列出規劃順序並等待確認 | 通過：兩個地點順序顯示且確認前未開始導航。此截圖以瀏覽器 mock 回覆測試 UI；不是 ROS 2 對端往返量測。 |
| [語音任務文字待檢視](screenshots/features/04-voice-task-transcript-awaiting-review.png) | 將「取消目前目的地，新增檢驗中心」放入語音/文字任務欄位 | 通過：指令仍待使用者檢視，尚未套用。這次以輸入辨識文字測試 UI，並未執行麥克風錄音或 ASR 推論。 |
| [語意解析結果供使用者確認](screenshots/features/05-voice-task-reviewed-before-apply.png) | 解析取消藥局、加入檢驗中心，顯示變更後勾選清單 | 通過：取消與新增內容可人工核對；確認套用前原任務仍在執行。 |
| [動態重規劃候選計畫](screenshots/features/06-dynamic-replanning-validated-candidate.png) | 模擬導航途中加入檢驗中心並等待背景規劃回覆 | 通過：候選順序顯示「已驗證、等待路段交接」，舊任務仍維持有效；測試回覆為瀏覽器 mock，不是外部 ROS 2 對端實測。 |
| [Android Auto 接收端狀態](screenshots/features/07-android-auto-receiver-panel.png) | 開啟 Android Auto 連線頁 | 通過：正確顯示目前無接收端的狀態。DHU 未在本次截圖流程啟動，因此這不是手機投影成功畫面。 |
| [CarPlay 連線頁](screenshots/features/08-carplay-integration-panel.png) | 開啟 CarPlay 整合頁 | 通過：顯示接收端尚未設定；未進行 iPhone 配對。 |
| [緊急停止模擬狀態](screenshots/features/09-emergency-stop-simulation.png) | 執行中導航按下 UI 緊急停止 | 通過：模擬車輛停止並顯示解除急停操作。這是軟體模擬按鈕，不是硬體急停或實車安全驗證。 |
| [390×844 手機版語音任務對話框](screenshots/features/10-mobile-voice-task-dialog-390x844.png) | 小螢幕下開啟任務編輯對話框並顯示指令文字 | 通過：對話框內容及套用按鈕可見，底部功能列仍可見；只代表該瀏覽器尺寸與此畫面。 |

## 自動測試結果

在 `11_LIMO_T35_Current_Security_Responsive_20261204/` 執行：

```bash
node --test tests/*.test.mjs
python3 -m unittest discover -s tests -v
```

- JavaScript：13 項通過，0 項失敗。
- Python：23 項執行，21 項通過、2 項略過，0 項失敗。略過項目需要未隨 GitHub 歸檔的 ASR 虛擬環境。
- Python browser workflow 使用 Chromium，涵蓋 10 種視窗尺寸的遮擋/溢出檢查，以及路線、任務變更、電梯、車機整合等互動流程。

測試結果佐證程式中的模擬與 UI 行為；不代表 ASR GPU 推論、實際 ROS 2 對端、Android/iPhone 投影、電梯設備或實車安全功能已完成現場驗收。
