# T35 還原前備份盤點（2026-12-04）

## 已確認可從 GitHub 還原

- 已遞迴盤點整個 `/home/ntut-icar/T35_car`：目前只有 `LIMO_T35_v1.1` 一個專案資料夾，沒有其他巢狀 Git repository。現行程式、文件、測試及資產均對應到 11 期歸檔；Python 快取位元碼可重建。

- GitHub `main` 上的 `07-11_LIMO_T35_Archive_20261204/` 含 07–11 五期完整程式、文件、資料、測試與 UI 快照；11 期程式檔與目前工作目錄逐一核對一致。少數差異是忽略的 Python `__pycache__` 位元碼，不影響還原。
- 07–11 的版本目錄內各有 `SHA256SUMS`；歸檔總覽與功能快照也有圖片校驗清單。本次已在本機驗證現有專案與快照清單。
- 目前 GitHub `main` 包含此盤點。GitHub 上的程式/文件提交、功能快照及原始歸檔皆可從 repository 重新 clone。
- 本機 2026-12-02 `.bundle` 引用的兩個 Git commit 物件也存在 GitHub repository 歷史中；bundle 本身不是必要還原來源。

## 尚未上傳，還原前要另行保存

| 項目 | 此機目前狀態 | 建議處理 |
|---|---:|---|
| Breeze ASR 原始 HF 權重 | 約 2.9 GiB，`models/breeze-asr-25-hf/` | 若要保留立即可用模型，先複製到外接磁碟/受控儲存。模型來源 commit 與下載/匯出方式記在 11 期 `docs/VOICE_DHU_INSTALL_LOG.md`。 |
| OpenVINO INT8 模型 | 約 1.5 GiB，`models/breeze-asr-25-int8/` | 建議一併備份；本目錄有 `export_breeze_asr.py` 可從原始模型重匯出，但需重做匯出與驗收。 |
| ASR Python 虛擬環境 | 約 1.7 GiB，`.venv-asr/` | 可用 `requirements-asr.txt` 重建；實際安裝套件版本另記於 09 期 `data/asr-installed-versions.txt`。若要省下重裝時間，另行備份環境。 |
| TLS/本機 CA | `~/.config/limo/lan-tls/`；含 CA/伺服器私鑰與憑證 | 不要上傳 GitHub。需要保留同一 HTTPS 身分時，請加密備份整個資料夾；否則重建 CA/伺服器憑證，並重新在用戶端安裝 CA 憑證。 |
| GitHub SSH 私鑰 | `~/.ssh/limo_llm_speed_up_ed25519` | 不要放進 repository。安全地備份私鑰與已知主機設定，或還原後建立新 SSH key 並登錄 GitHub。 |

**模型校驗：** `recovery/ASR_MODEL_FILES_SHA256SUMS` 記錄本次本機 `models/breeze-asr-25-hf/` 與 `models/breeze-asr-25-int8/` 內 29 個檔案的 SHA-256。先將模型目錄複製到備份位置，再於保留 `models/...` 路徑結構的資料夾執行 `sha256sum -c recovery/ASR_MODEL_FILES_SHA256SUMS`（若在專案根目錄執行，將此清單放在 `recovery/` 下）。模型本體沒有上傳到 GitHub。

## 其他已發現的本機檔案

- `kernel.errors.txt` 是本機 OpenVINO/GPU 核心診斷文字，已另存於 `recovery/diagnostics/kernel.errors.txt`。
- `__pycache__/` 是可重建的 Python 位元碼；不需備份。除專案來源外的下載快取、虛擬環境、私人金鑰、憑證及原始錄音不會放進 GitHub。
- 本次檢查時未偵測到掛載在 `/mnt` 或 `/media` 的外接備份磁碟；這台電腦上的模型權重與金鑰若只留在本機，還原時會一併消失。

## 還原後重建

從零安裝的新機完整步驟見 [11 期新機部署手冊](11_LIMO_T35_Current_Security_Responsive_20261204/DEPLOY_FROM_SCRATCH.md)。


1. Clone `https://github.com/Jimmy0108/LLM_speed-up.git`，進入 `07-11_LIMO_T35_Archive_20261204/11_LIMO_T35_Current_Security_Responsive_20261204/`。
2. 按 `README_T35.md` 重新安裝 ROS 2/ASR 套件；若要啟用語音，恢復模型目錄或依安裝紀錄下載並重新匯出。
3. TLS CA/伺服器憑證和 SSH key 應從安全備份恢復，或重新產生並更新用戶端信任/ GitHub key。
4. 還原後執行各版本 `sha256sum -c SHA256SUMS`，再按部署與測試說明驗收。
