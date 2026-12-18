#!/usr/bin/env sh
# layered-agent-memory installer. Idempotent; touches only the paths printed below.
# Usage: ./install.sh [--vault DIR] [--systemd] [--claude-hooks] [--uninstall]
set -eu
SRC=$(cd "$(dirname "$0")" && pwd)
DEST="$HOME/.local/share/layered-agent-memory"
BIN="$HOME/.local/bin/hafiza"
CONF="$HOME/.config/hafiza/env"
VAULT="" SYSTEMD=0 HOOKS=0 UNINSTALL=0
while [ $# -gt 0 ]; do
  case "$1" in
    --vault) VAULT="$2"; shift 2 ;;
    --systemd) SYSTEMD=1; shift ;;
    --claude-hooks) HOOKS=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    -h|--help) sed -n 2,3p "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
command -v python3 >/dev/null || { echo "python3 (3.10+) is required" >&2; exit 1; }

if [ "$UNINSTALL" = 1 ]; then
  for u in hafiza-uyku.timer hafiza-sabah.timer hafiza-gozlem.timer hafiza-ram.timer; do systemctl --user disable --now "$u" 2>/dev/null || true; done
  rm -f "$HOME"/.config/systemd/user/hafiza-* "$BIN"
  rm -rf "$DEST"
  echo "Removed program files. Your notes, $CONF and ~/.local/state/hafiza were kept."
  echo "Remove the hafiza hooks from ~/.claude/settings.json by hand if you added them."
  exit 0
fi

mkdir -p "$DEST" "$(dirname "$BIN")" "$(dirname "$CONF")"
cp -R "$SRC/hafiza" "$SRC/evals" "$DEST/"
printf '#!/bin/sh\nexec python3 "%s/hafiza/hafiza.py" "$@"\n' "$DEST" > "$BIN"
chmod +x "$BIN"
[ -f "$CONF" ] || cp "$SRC/env.example" "$CONF"
if [ -n "$VAULT" ]; then
  # Python replaces the line literally, so paths with | & \ or spaces are safe; runs on every install.
  python3 - "$CONF" "$VAULT" <<'PY2'
import os, sys
from pathlib import Path
conf, vault = Path(sys.argv[1]), os.path.abspath(os.path.expanduser(sys.argv[2]))
lines = conf.read_text(encoding="utf-8").splitlines()
lines = [l for l in lines if not l.startswith("HAFIZA_VAULT=")] + [f"HAFIZA_VAULT={vault}"]
conf.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"HAFIZA_VAULT={vault}")
PY2
fi
echo "Installed: $DEST, command: $BIN, settings: $CONF"

if [ "$SYSTEMD" = 1 ]; then
  mkdir -p "$HOME/.config/systemd/user"
  for u in hafiza-uyku hafiza-sabah hafiza-gozlem hafiza-ram; do cp "$SRC/systemd/$u.service" "$SRC/systemd/$u.timer" "$HOME/.config/systemd/user/"; done
  systemctl --user daemon-reload
  systemctl --user enable --now hafiza-uyku.timer hafiza-sabah.timer hafiza-gozlem.timer hafiza-ram.timer
  echo "Timers: nightly consolidation 04:10, memory drain every 30 min, morning agent 07:30, hourly observability."
fi

if [ "$HOOKS" = 1 ]; then
  python3 - "$DEST" <<'PY'
import json, os, shlex, shutil, sys, time
from pathlib import Path
dest = sys.argv[1]
path = Path.home() / ".claude" / "settings.json"
data = {}
if path.exists():
    shutil.copy(path, path.with_name(f"settings.json.bak-{int(time.time())}"))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        sys.exit(f"{path} is not valid JSON; fix it first (a backup was saved). Hooks not added.")
hooks = data.setdefault("hooks", {})
wanted = {"SessionStart": "acilis.py --hook claude", "PostToolUse": "baglam_bekci.py", "Stop": "bitti_bildir.py"}
for event, script in wanted.items():
    name, *args = script.split()
    cmd = " ".join(["python3", shlex.quote(f"{dest}/hafiza/{name}"), *args])
    entries = hooks.setdefault(event, [])
    if not any(script.split()[0] in h.get("command", "") for e in entries for h in e.get("hooks", [])):
        entries.append({"hooks": [{"type": "command", "command": cmd, "timeout": 15}]})
path.parent.mkdir(parents=True, exist_ok=True)
tmp = path.with_name(".settings.json.hafiza-tmp")
tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
os.replace(tmp, path)
print(f"Claude Code hooks added to {path} (backup saved next to it).")
PY
fi
echo "Next: set HAFIZA_VAULT in $CONF, then run: hafiza --help"
