# MTP Draft Head（未納入版控，二進位過大）

| 檔案 | 大小 | SHA256 來源 | 用途 |
|---|---:|---|---|
| `mtp-gemma-4-12B-it-Q4_0.gguf` | 254 MB | unsloth/gemma-4-12B-it-qat-GGUF `MTP/` | **實測最佳**（decode 13.2 t/s） |
| `mtp-gemma-4-12b-it-Q8_0.gguf` | 465 MB | unsloth/gemma-4-12b-it-GGUF `MTP/` | 非 QAT 版，較慢（12.2 t/s） |

下載方式：
```python
from huggingface_hub import hf_hub_download
hf_hub_download("unsloth/gemma-4-12B-it-qat-GGUF",
                "MTP/mtp-gemma-4-12B-it-Q4_0.gguf", local_dir="./dl")
```

本地路徑：`~/Desktop/LLM_faster/11_28/實驗12B/mtp/dl/MTP/`

架構：`gemma4-assistant`，4 層、1024 維、`embedding_length_out=3840`（對齊 12B）、
`shared_kv_layers=4`（與 target 共用 KV）、0.4B 參數。
