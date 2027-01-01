#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail
ROOT="$HOME/.jarvis_agent"
mkdir -p "$ROOT"
echo "[JARVIS] Preparing Termux environment..."
if command -v termux-setup-storage >/dev/null 2>&1; then termux-setup-storage || true; for i in $(seq 1 30); do [ -d "$HOME/storage/downloads" ] && break; sleep 2; done; fi
if ! command -v pkg >/dev/null 2>&1; then echo "This installer must run inside Termux."; exit 1; fi
pkg update -y
pkg install -y python git curl unzip
pkg install -y rclone || echo "[JARVIS] rclone unavailable; Drive upload will remain pending."
python - <<'PY'
import urllib.request, pathlib, hashlib
base="https://raw.githubusercontent.com/PrajjavalAI/JARVIS_TERMAX_INSTALLER/main/tools/"
root=pathlib.Path.home()/".jarvis_agent"
root.mkdir(parents=True,exist_ok=True)
for name,minimum in (("jarvis_termux_agent.py",1000),("autonomous_project_runner.py",5000)):
    req=urllib.request.Request(base+name,headers={"User-Agent":"JARVIS-Termux-Installer"})
    data=urllib.request.urlopen(req,timeout=60).read()
    if len(data)<minimum: raise SystemExit(name+" download incomplete")
    compile(data.decode("utf-8"),name,"exec")
    (root/name).write_bytes(data)
    print("Downloaded",name,len(data),"bytes","SHA256",hashlib.sha256(data).hexdigest())
PY
python "$ROOT/jarvis_termux_agent.py"
echo "[JARVIS] Bootstrap finished. Report: $ROOT/last_report.json"
