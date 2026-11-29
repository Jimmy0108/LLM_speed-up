# G14 runsheet — n-max × adaptive 混合配方

合併 4 個 session（未鎖頻，±20% 變異）；結論只看同 session paired 比較。

| 配方 | 短答 | 中答 | 長答 | JSON | 導航E2E |
|---|---:|---:|---:|---:|---:|
| n-max 3 | 25.2 | 26.1 | 26.9 | 45.6 | 588 ms |
| n-max 5 | 25.5 | 25.9 | 26.0 | 60.2 | 591 ms |
| n-max 8 | 21.1 | 22.9 | 18.9 | 68.4 | 737 ms |
| n-max 8 + adaptive(0.25/0.55) | 18.9 | 20.4 | 21.2 | 77.3 | 585 ms |

## 結論

- 一般問答最佳 **n-max 5（26 t/s）**；n8 掉到 18.9（−27%），因 per-position 接受率衰減快、多算的 draft 全丟。
- JSON 最佳 **n8（68–80）**；n5 只有 60。
- **`--spec-adaptive` 對一般問答有害**（18.9–21.2 vs 26.0）：門檻 lo=0.25 高於一般問答的 accept 0.20，會持續縮 n。
- 單一 server 三吃：**固定 n-max 5**。

逐筆：`raw/mixed_*.jsonl`｜合併：`raw/mixed_pooled.json`