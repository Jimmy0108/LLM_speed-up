# Jetson Orin NX LLM 推論與導航實驗

本 repository 收錄 Jetson Orin NX 16GB 上的 LLM 推論、導航任務與車機整合實驗，包含 llama.cpp、TensorRT Edge-LLM、LoRA 導航模型、MTP 投機解碼、KV 前綴快取、ROS 2 與 LIMO T35 UI。

> 資料更新至 2026-12-02。模型權重不納入 repository；Gemma 4 12B Nav-LoRA v7 與 Ornith 1.5 9B v6 的量化模型是推論用 GGUF，訓練權重與訓練流程不在此 repo。

## 如何閱讀比較數據

- **唯一跨模型主表**只收錄 05 的同一套測試、同一組硬體/llama.cpp 設定，且表中每列都有完整欄位的模型配置。
- 沒有在相同條件下測齊這些欄位的模型或框架（例如 12B、Edge-LLM）不放進主表，改在各自章節列為單模型實驗，不與主表數字混比。
- 單模型內的 MTP、cache 或 prompt 對照會各自成表；只比較同表內相同測試條件的結果。未測項目不以空白或破折號填入比較表。

## Repository 導覽

| 目錄 | 內容 | 入口 |
|---|---|---|
| `00_研究與目標文件/` | 技術研究、公開數據與目標分析 | [研究資料](00_研究與目標文件/) |
| `01_Gemma4_E4B_Google/` | Gemma 4 E4B：Edge-LLM、Q4_0、Q4_K_M + MTP | [E4B 實驗](01_Gemma4_E4B_Google/README.md) |
| `02_Qwen3.5-9B_RedHat/`、`03_Qwen3.5-4B/` | Qwen 對照實驗 | [Qwen 9B](02_Qwen3.5-9B_RedHat/README.md)、[Qwen 4B](03_Qwen3.5-4B/README.md) |
| `04_Ornith-1.5-9B/` | Ornith v6 Nav-LoRA、MTP、Edge-LLM 嘗試 | [Ornith v6 實驗](04_Ornith-1.5-9B/README.md) |
| `05_全模型消融實驗_20261126/` | 跨模型公平消融、評估程式與測試資料 | [公平消融報告](05_全模型消融實驗_20261126/全模型消融實驗報告.md) |
| `06_Gemma4極致化_20261127/` | E4B 推論極致化、Gemma 12B Nav-LoRA v7 及 ROS 2 | [12B Nav-LoRA 總結](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/總結_端到端與記憶體_20261201.md) |
| `07_LIMO_T35_UI_20261202/` | T35 車機 UI、ROS 2 規劃整合、延遲與測試 | [車機總覽](07_LIMO_T35_UI_20261202/README.md) |
| `08_LIMO_T35_Dynamic_Replanning_20261203/` | 動態重規劃模擬、端到端延遲前後對照 | [重規劃歸檔](08_LIMO_T35_Dynamic_Replanning_20261203/README.md) |
| `09_LIMO_T35_Voice_DHU_20261203/` | 本機 Breeze ASR 25、語音任務預覽、Android Auto DHU 安裝與驗收 | [語音與 DHU 歸檔](09_LIMO_T35_Voice_DHU_20261203/README.md) |

## 同條件跨模型比較

以下數據只取自 [05 全模型公平消融](05_全模型消融實驗_20261126/全模型消融實驗報告.md)。共通條件為 Jetson Orin NX 16GB / MAXN_SUPER、llama.cpp build-sm87、llama.cpp `/completion` 評估；`-c 4096 -t 6 -ngl 99 -fa on`、KV q8_0、相同 prompt 與資料。test/holdout 為 124/30 題 EM，decode 是 `ignore_eos` 強制生成 64 token，E2E 中位數來自同一份 124 題評估。

| 模型 / 配置 | MTP | RAM (GB) | Test EM (124) | Holdout EM (30) | Prefill (tok/s) | Decode 固定 64 (tok/s) | E2E 中位 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Gemma 4 E4B Q4_K_M | 關 | 10.0 | 0.823 | 0.700 | 219 | 13.3 | 1,207 |
| Gemma 4 E4B Q4_K_M | 開 | 10.3 | 0.823 | 0.700 | 248 | 18.2 | 907 |
| Gemma 4 E4B Q4_0 | 關 | 10.3 | 0.629 | 0.600 | 248 | 14.2 | 1,169 |
| Ornith 1.5 9B v6 Q4_K_M Nav-LoRA | 關 | 10.4 | 1.000 | 0.933 | 158 | 9.9 | 1,731 |
| Ornith 1.5 9B v6 Q4_K_M Nav-LoRA | 開 | 12.3 | 1.000 | 0.933 | 171 | 18.9 | 1,242 |
| Qwen 3.5 4B Q4_K_M | 關 | 9.6 | 0.806 | 0.700 | 242 | 12.7 | 979 |

> **解讀限制：** Ornith v6 是導航 LoRA 微調模型；Gemma 4 E4B 與 Qwen 3.5 4B 在此消融中未微調，因此正確率差異不能只歸因於模型架構。Prefill、固定長度 decode、E2E 是不同測量項目，不應互相替代。完整原始數據、功耗/溫度與重現指令見 05 報告。

**未列入主表的原因：** Gemma 4 12B Nav-LoRA v7、Qwen 3.5 9B Edge-LLM、TensorRT Edge-LLM 等沒有在 05 的相同配置下取得主表所有欄位；相關成績保留在各自報告，不補入異條件數據。

## 單模型實驗摘要

以下是各模型自己的消融或部署結果，不作為跨模型排名。

### Gemma 4 12B Nav-LoRA v7

在 124 題導航測試中，MTP、KV 前綴快取與 answer-prefix 修正分階段測量。此主模型是使用者提供的已合併 LoRA GGUF（約 7.366 GB），不包含於 repo；MTP draft head 需另行取得。

| 單模型配置 | Test EM / F1 | E2E 中位 (ms) | Prefill 中位 (ms) | Decode (tok/s) |
|---|---:|---:|---:|---:|
| 無 MTP、cache off | 0.9032 / 0.9366 | 2,420 | 1,118 | 5.82 |
| MTP n=5、cache off | 0.9032 / 0.9366 | 1,688 | 1,187 | 13.20 |
| MTP n=5、KV 前綴快取 | 0.9032 / 0.9366 | 778 | 175 | 13.88 |
| MTP、KV 快取與思考通道修正 | 0.9435 / 0.9726 | 769 | 208 | 14.28 |

短句互動另測得 594–790 ms；19 點長句約 2.7 秒起，部分測次會漏掉一個重複停靠點。這些 live 測試不放入上表，因為輸入、輸出長度與量測條件不同。

- [12B 部署與 124 題基線](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/12B部署與實測.md)
- [MTP 投機解碼](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/MTP投機解碼_12B.md) · [KV 前綴快取](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/KV前綴快取_12B.md)
- [長句、思考通道與 TCP 橋接](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/長句與網路橋接.md) · [端到端與記憶體總結](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/總結_端到端與記憶體_20261201.md)

### Ornith 1.5 9B v6 Nav-LoRA

Ornith v6 的 MTP tensor（`blk.32.nextn.*`）內含於 Q4_K_M GGUF，不需額外 draft model。下表是同一組 124 題 cache ON/OFF 配對結果；兩種模式逐題輸出一致。

| Prefix cache | Test EM / F1 (124) | E2E 中位 (ms) | Prefill (ms) | Decode (tok/s) | 100 次 p95 (ms) |
|---|---:|---:|---:|---:|---:|
| 關 | 1.0000 / 1.0000 | 1,282 | 866 | 16.88 | 1,341 |
| 開 | 1.0000 / 1.0000 | 886 | 284 | 16.77 | 584 |

`nav_holdout_v1` 30 題 EM 0.9333、Set-F1 0.9867。此模型在 05 固定 64-token decode 測試中，MTP off/on 為 9.9/18.9 tok/s；該數據列於上方統一主表。Ornith v6 的方法、記憶體與部署細節見 [模型 README](04_Ornith-1.5-9B/README.md)、[部署報告](04_Ornith-1.5-9B/ornith-v6-deploy-report.md)、[記憶體分析](04_Ornith-1.5-9B/ornith-v6-memory-analysis.md) 和[與 12B 的配對測試](06_Gemma4極致化_20261127/12B_gemma4_nav_lora_v7/報告/Ornith9B終端機實測.md)。

### Gemma 4 E4B

E4B 有 Edge-LLM INT4、llama.cpp Q4_0、Q4_K_M + MTP 等不同量化與工作負載。自然思考內容調參最高 40.5 tok/s；05 統一固定 64-token decode 中 Q4_K_M + MTP 為 18.2 tok/s。兩者不是同一 workload，不放在同一比較排名。詳見 [E4B 方法與數據說明](01_Gemma4_E4B_Google/README.md) 及 [E4B 極致化報告](06_Gemma4極致化_20261127/報告/總結.md)。

## LIMO T35 車機 UI 與 ROS 2 整合

[07 專案](07_LIMO_T35_UI_20261202/) 包含可在 T35/Ubuntu 22.04 執行的車機示範介面、本機 Python HTTP 服務、ROS 2 規劃接點、測試與逐筆延遲資料。網頁地圖涵蓋 B1、1F、2F，共 33 個示範地點；路徑依走廊圖用 Dijkstra 計算。

以下是 T35 Chrome 車機端到端測量，並非 LLM 跨模型 benchmark：

| 場景 | 樣本數 | 網頁 E2E (ms) | ROS 2 往返 (ms) | 路線結果 |
|---|---:|---:|---:|---|
| 兩站重新規劃 | 3 | 平均 774.8（751.5–803.7） | 平均 767.7 | 3/3 順序正確 |
| 三層六站重新規劃 | 3 | 平均 3,228.2（3,039.8–3,558.8） | 平均 3,221.2 | 3/3 六站正確 |
| 跨樓層折返、取消一站 | 1 | 2,158.0 | 2,152.3 | 5 站正確，取消點未納入 |

相同句子重送時，本機快取回覆為 5.6 ms，沒有再呼叫 ROS 2；這個數字是 cache hit，不與新請求延遲混在上表。CSV 另有兩筆 Python HTTP 交叉驗證。計時不含使用者確認後的動畫、電梯或實車行駛。

目前車輛位置、電梯、電量、感測器、行駛動畫與急停皆為**模擬**；急停不是實車硬體急停。車機主要透過 ROS 2 Humble `/ornith/nav/request` 與 `/ornith/nav/response` topics 通訊。TCP 9000/舊 UDP 是另外驗證的規劃橋接模式，不是車機目前的主要路徑。Android Auto 的實機投影/觸控/音訊與 CarPlay 接收功能尚未驗收。

在 T35 解壓後的專案目錄執行：

```bash
source /opt/ros/humble/setup.bash
bash start.sh
```

詳細流程與測試指令見 [車機 README](07_LIMO_T35_UI_20261202/README.md) 和 [部署手冊](07_LIMO_T35_UI_20261202/README_T35.md)；原始量測見 [`latency.csv`](07_LIMO_T35_UI_20261202/data/latency.csv)。

[08 動態重規劃模擬](08_LIMO_T35_Dynamic_Replanning_20261203/README.md) 收錄行駛中任務更新、最新版本交接、備用順序，以及關閉本機快取的修改前後延遲。

## 重現與資料

主要 LLM 推論環境為 Jetson Orin NX 16GB / MAXN_SUPER / CUDA 13.2 / llama.cpp SM87 build。每份專項報告列出自身的硬體、軟體版本、命令與限制；跨模型主表只採用 05 中共通 protocol 的配置。

```bash
# E4B + MTP：從 repository 根目錄執行
bash 01_Gemma4_E4B_Google/方法C_llama.cpp_Q4KM_MTP/run-gemma4-mtp.sh

# 12B Nav-LoRA v7 + MTP：需另備主模型與 draft GGUF
llama-server -m gemma-4-12b-nav-lora-v7-Q4_K_M.gguf \
  -md mtp-gemma-4-12B-it-Q4_0.gguf \
  --spec-type draft-mtp --spec-draft-n-max 5 --spec-draft-n-ubatch 64 \
  -ngl 99 -fa on -c 2048 -b 1024 -ub 256 -t 4 \
  -ctk q8_0 -ctv q8_0 -np 1 --swa-full --reasoning off
```

- 05：共通測試集、評估程式、固定長度 decode 原始數據及跨模型比較。
- 06：Gemma 4 E4B 與 12B 的 runsheet、逐題輸出、部署/整合報告。
- 07：LIMO T35 UI、測試、`latency.csv` 與測試句。

不同 JetPack、llama.cpp build、prompt/cache 狀態或輸出長度會改變效能；不要把單次峰值當成可直接比較的基準。
