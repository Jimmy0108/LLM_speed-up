#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
test -x .venv-asr/bin/python || { echo '請先依 DEPLOY_FROM_SCRATCH.md 建立 .venv-asr'; exit 1; }
.venv-asr/bin/pip install -r requirements-kws.txt
if test -d models/kws; then
  echo 'models/kws 已存在，保留現有模型；請核對 docs/KWS_NAVIGATION.md 的必要檔案。'
  exit 0
fi
stage="$(mktemp -d)"
trap 'rm -rf -- "$stage"' EXIT
curl -fL --retry 2 -o "$stage/model.tar.bz2" \
  https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01.tar.bz2
echo "b2f7c89690dc8ce4c6ed6afeab7cd800c36ad1421fb6b6302b4a4b194cf7f35f  $stage/model.tar.bz2" | sha256sum -c -
mkdir -p models
python3 - "$stage/model.tar.bz2" "$stage" <<'PY'
from pathlib import Path
import sys,tarfile
root=Path(sys.argv[2]).resolve()
with tarfile.open(sys.argv[1]) as archive:
    for entry in archive.getmembers():
        target=(root/entry.name).resolve()
        if root not in target.parents or not (entry.isfile() or entry.isdir()):
            raise ValueError('模型壓縮包含不允許的路徑或檔案類型')
    archive.extractall(root)
PY
mv -- "$stage/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01" models/kws
echo 'KWS 已準備；需在網頁點選啟用並允許麥克風。'
