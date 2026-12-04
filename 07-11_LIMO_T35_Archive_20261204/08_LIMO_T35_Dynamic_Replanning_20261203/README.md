# LIMO T35 動態重規劃模擬：歸檔 08

**歸檔日期：2026-12-03。** 本目錄是可獨立閱讀與啟動的完整專案快照，延續 [07 基準車機歸檔](../07_LIMO_T35_UI_20261202/README.md)，在模擬導航中加入行駛期間更新任務、背景候選計畫與安全交接。

> `07`、`08`、`09` 是按日期保存的完整快照，不是 patch 疊加流程。本目錄保留共同 UI、ROS 2、部署與測試檔，讓這份歸檔單獨可用。後續 [09 語音與 DHU 快照](../09_LIMO_T35_Voice_DHU_20261203/README.md) 再加入語音輸入和 DHU 安裝紀錄。

## 本期功能

| 功能 | 行為 |
|---|---|
| 任務更新 | 模擬行駛期間可新增/移除目的地；目前路段繼續執行，候選計畫在背景取得。 |
| 計畫版本 | 每次更新建立新版本；過期回覆會丟棄，避免舊候選覆蓋新任務。 |
| 路徑與交接 | 驗證候選順序涵蓋必要地點且每站一次；只在路段終點或電梯抵達後，從當前模擬位置重新計算 Dijkstra 路徑並交接。 |
| 備援與停等 | 對端逾時、回覆不合法或路徑不可達時，依表單順序重算；仍不可達就停在交接點。暫停或模擬急停時不切換計畫。 |

這些行為依據模擬走廊圖和導航階段。尚未整合 Nav2 Goal 交接、真實定位/Costmap、動態障礙物或獨立硬體安全層。

## 首次規劃延遲：修改前後

同一六站文字，在 T35 Chrome 測首次規劃結果；每階段 3 次、關閉 T35 本機 cache。單位為毫秒。此測量是修改期間的 UI/ROS 2 整合檢查，不是受控的模型效能基準。

| 版本 | 網頁 E2E 平均 | 網頁 E2E 中位 | 網頁 E2E 範圍 | 網頁 E2E − ROS 2 平均 |
|---|---:|---:|---:|---:|
| 修改前 | 2,177.0 | 2,069.5 | 2,060.4–2,401.0 | 7.7 |
| 修改後 | 2,138.5 | 2,141.0 | 2,103.1–2,171.3 | 6.1 |

平均差約 38.5 ms，但中位數反而增加約 71.5 ms；樣本各 3 次，對端負載與推論/prompt-cache 狀態未控制，因此**不能據此宣稱重規劃改動提升延遲**。首次規劃仍只做一次 HTTP/ROS 2 往返；背景規劃由行駛中的任務更新觸發。

另一次獨立模擬取消目前目的地並新增兩站，背景規劃 ROS 2 往返為 **1,095.6 ms**。車輛等待時仍完成原路段，收到候選後提交 V2；此值不屬於上表首次規劃的前後對照。

原始逐筆數據在 [data/latency.csv](data/latency.csv)，用例原文與回覆在 [data/cases.json](data/cases.json)。

## 程式、文件與驗證

| 路徑 | 用途 |
|---|---|
| `site/dynamic-navigation.js` | 候選計畫、版本、路段交接、備援與停等狀態 |
| `ros_planner.py` | ROS 2 請求/回覆接點（沿用基準版） |
| [docs/NAVIGATION_LOGIC.md](docs/NAVIGATION_LOGIC.md) | 狀態流程、交接條件、限制與實車延伸點 |
| [README_T35.md](README_T35.md) | 部署與操作手冊 |
| `tests/` | 導航與動態重規劃測試 |
| `SHA256SUMS` | 主要程式與測試檔校驗值 |
| `THIRD_PARTY_LICENSES.txt` | 第三方元件授權 |

本快照記錄通過 11 項 JavaScript 測試，以及 15 項 Python/瀏覽器測試。可於 T35/ROS 2 Humble 環境重跑：

```bash
source /opt/ros/humble/setup.bash
bash start.sh --check
sha256sum -c SHA256SUMS
node --test tests/*.test.mjs
ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=87 python3 -B -m unittest discover -s tests -v
```

## 歸檔時間線

- [07 — 基準車機 UI 與初始整合量測](../07_LIMO_T35_UI_20261202/README.md)
- **08 — 行駛中動態重規劃模擬：本目錄**
- [09 — 本機語音導航與 Android Auto DHU](../09_LIMO_T35_Voice_DHU_20261203/README.md)

> UI 執行畫面快照：[查看此版本畫面](../screenshots/08_LIMO_T35_Dynamic_Replanning_20261203.png)（1440×960 Chromium 模擬畫面，非實車照片）。
