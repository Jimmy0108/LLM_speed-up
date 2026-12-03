# LIMO T35 語音導航與 Android Auto DHU 歸檔

2026-12-03。延續 [動態重規劃模擬](../08_LIMO_T35_Dynamic_Replanning_20261203/README.md)，新增本機 Breeze ASR 25 語音輸入、任務指令預覽、同音建議，並在 T35 安裝 Google Android Auto DHU 2.1。

| 內容 | 入口 |
|---|---|
| 實際安裝、套件版本與驗收 | [T35 語音與 DHU 安裝紀錄](docs/VOICE_DHU_INSTALL_LOG.md) |
| 介面、模型匯出、確認流程 | [語音導航操作與技術手冊](docs/VOICE_NAVIGATION.md) |
| 導航、重規劃及交接邏輯 | [模擬導航邏輯與延伸手冊](docs/NAVIGATION_LOGIC.md) |
| 逐筆辨識資料 | [ASR 延遲 CSV](data/asr-latency.csv) |
| 套件依賴紀錄 | [實際 Python 安裝版本](data/asr-installed-versions.txt) |
| 車機部署 | [T35 部署手冊](README_T35.md) |

語音在 T35 上由 OpenVINO 跑 Iris Xe，ASR 回覆是可修改的文字。行駛中的取消和新增先預覽勾選，再套用原有的背景重規劃流程。DHU 是桌面 Android Auto 接收器。已核對 2.1-linux 版本及車機可找到接收器。實際手機投影與真人現場語音待對應硬體驗收。

歸檔收錄可執行程式、依賴說明和測試資料。GPU 模型、DHU 可執行檔、語音錄音和虛擬環境留在 T35。
