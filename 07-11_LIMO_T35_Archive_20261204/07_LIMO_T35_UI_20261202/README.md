# LIMO T35 車機 UI 與 ROS 2 規劃：基準歸檔

**歸檔日期：2026-12-02。** 這是 T35 車機專案的基準快照，收錄三層地圖 UI、ROS 2 文字規劃整合、車機延遲量測和部署/測試文件。

> `07`、`08`、`09` 是按日期保存的**完整專案快照**，不是要依序覆蓋的 patch。要取得各期功能，請在對應目錄使用該期完整程式；`08` 加入動態重規劃模擬，`09` 再加入語音輸入與 DHU 安裝紀錄。後續快照保留共同檔案是為了各自可讀取與驗收。

## 本期內容

- **地圖與導航 UI：** B1、1F、2F 三層共 33 個示範地點；支援搜尋/點選地點、顯示規劃順序，並以走廊圖和 Dijkstra 計算路徑。
- **ROS 2 規劃：** T35 使用 ROS 2 Humble，透過 `/ornith/nav/request` 與 `/ornith/nav/response` (`std_msgs/msg/String`) 送出文字並接收地點 JSON。相同文字可沿用 T35 記憶體快取。
- **車機呈現：** 地圖縮放、定位置中、跨樓層電梯等待/搭乘示意，以及 Android Auto / CarPlay 資訊頁。
- **本期不包含：** 行駛中背景重規劃與語音辨識；這些功能分別記錄於 [08 動態重規劃](../08_LIMO_T35_Dynamic_Replanning_20261203/README.md) 和 [09 語音與 DHU](../09_LIMO_T35_Voice_DHU_20261203/README.md)。

## T35 Chrome 端到端量測

資料來自 2026-12-02 T35 上的 Chrome 測試，延遲單位為毫秒。每次新規劃都關閉 T35 本機快取；新請求由 ROS 2 對端處理，結果顯示後等待使用者確認。這些數據是車機整合延遲，不是模型間效能排名。

| 場景 | 新請求樣本數 | 網頁 E2E 平均 | ROS 2 往返平均 | 結果 |
|---|---:|---:|---:|---|
| 兩站重新規劃 | 3 | 774.8 (751.5–803.7) | 767.7 | 3/3 順序正確 |
| 三層六站重新規劃 | 3 | 3,228.2 (3,039.8–3,558.8) | 3,221.2 | 3/3 六站順序正確 |
| 跨樓層折返並取消一站 | 1 | 2,158.0 | 2,152.3 | 五站正確；取消站點未納入 |

同句重送的 cache hit 為網頁 5.6 ms，且沒有再次呼叫 ROS 2；它不與新請求的延遲混算。另有兩筆 Python HTTP API 交叉驗證，詳見 [逐筆 latency.csv](data/latency.csv) 與 [測試原句 cases.json](data/cases.json)。

### 計時與限制

- 網頁 E2E 從瀏覽器呼叫本機 HTTP API 起，至瀏覽器收到並解析完整回覆止；ROS 2 往返從發出 topic 請求至收到完整回覆。
- 測試未控制對端模型推論和 prompt-cache 狀態；小樣本適合確認整合流程，不宜解讀為模型或版本的嚴格效能差異。
- 地圖、車輛位置、電梯、行駛動畫、電量/感測器和急停均為示範；急停不是實車硬體安全功能。實機導航尚需接線與驗收。
- 已測尺寸包含 1280×720、800×480、320×568；手機 Android Auto 投影、觸控、音訊和拔線重連待實機驗收。

## 檔案與驗證

| 路徑 | 用途 |
|---|---|
| `site/`、`start.py`、`start.sh` | 車機前端與本機 HTTP 服務 |
| `ros_planner.py` | ROS 2 規劃請求/回覆接點 |
| `README_T35.md` | 部署與操作手冊 |
| `data/` | 延遲 CSV 與測試用例 |
| `tests/` | 瀏覽器、導航、ROS 2、DHU/UDP 測試 |
| `SHA256SUMS` | 主要歸檔程式與測試檔校驗值 |
| `THIRD_PARTY_LICENSES.txt` | 第三方元件授權 |

```bash
source /opt/ros/humble/setup.bash
bash start.sh --check
sha256sum -c SHA256SUMS
node --test tests/navigation.test.mjs
ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=87 python3 -B -m unittest discover -s tests -v
```

部署步驟與操作驗收見 [README_T35.md](README_T35.md)。

## 歸檔時間線

- **07 — 基準車機與初始延遲：** 本目錄。
- **08 — 動態重規劃模擬：** [變更摘要、前後量測和導航邏輯](../08_LIMO_T35_Dynamic_Replanning_20261203/README.md)。
- **09 — 語音導航與 Android Auto DHU：** [ASR、DHU、測試數據和部署說明](../09_LIMO_T35_Voice_DHU_20261203/README.md)。

> UI 執行畫面快照：[查看此版本畫面](../screenshots/07_LIMO_T35_UI_20261202.png)（1440×960 Chromium 模擬畫面，非實車照片）。
