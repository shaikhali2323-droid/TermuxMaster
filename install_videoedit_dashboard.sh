#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail

ROOT="$HOME/TermuxMaster"
MASTER="$ROOT/master.py"
BACKUP="$ROOT/backups"
mkdir -p "$BACKUP"

[ -f "$MASTER" ] || { echo "ERROR: master.py missing"; exit 1; }

STAMP="$(date +%Y%m%d_%H%M%S)"
cp -p "$MASTER" "$BACKUP/master_before_videoedit_dashboard_$STAMP.py"
echo "Backup created."

python - "$MASTER" <<'PY'
import sys
from pathlib import Path

p = Path(sys.argv[1])
src = p.read_text()
marker = "VIDEOEDIT_DASHBOARD_PANEL_V1"
anchor = '<a href="/?action=watch_start"><button>▶ Start Watcher</button></a>'

if marker in src:
    print("Dashboard panel already installed. No duplicate changes.")
    raise SystemExit(0)

if src.count(anchor) != 1:
    print("ERROR: Watcher button anchor not found uniquely.")
    print("No changes made.")
    raise SystemExit(2)

helper = r'''
# VIDEOEDIT_DASHBOARD_PANEL_V1
def videoedit_dashboard_panel():
    import html
    from pathlib import Path

    base = Path.home() / "storage" / "shared" / "VideoEdit"
    folders = {
        "Row": base / "Row",
        "Style": base / "Style",
        "Export": base / "Export",
    }
    extensions = {
        ".mp4", ".mov", ".mkv", ".avi", ".webm",
        ".jpg", ".jpeg", ".png", ".webp",
        ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac",
        ".txt", ".srt"
    }

    counts = {}
    for name, folder in folders.items():
        try:
            counts[name] = sum(
                1 for f in folder.rglob("*")
                if f.is_file() and f.suffix.lower() in extensions
            )
        except Exception:
            counts[name] = "Unavailable"

    try:
        watcher_state = "RUNNING" if running("auto_watch.py") else "STOPPED"
    except Exception:
        watcher_state = "UNKNOWN"

    log_candidates = [
        Path.home() / "TermuxMaster" / "logs" / "video_watch.log",
        Path.home() / "TermuxMaster" / "video_watch.log",
        Path.home() / "VideoEdit" / "video_watch.log",
    ]
    log_text = "No watcher log found yet."
    for log in log_candidates:
        try:
            if log.is_file():
                lines = log.read_text(errors="replace").splitlines()
                log_text = "\n".join(lines[-8:]) or "Log is empty."
                break
        except Exception:
            pass

    try:
        exports = sorted(
            (f for f in folders["Export"].iterdir()
             if f.is_file() and f.suffix.lower() == ".mp4"),
            key=lambda f: f.stat().st_mtime,
            reverse=True
        )[:6]
        export_html = "".join(
            "<div style='padding:5px 0;border-bottom:1px solid #334155'>"
            + html.escape(f.name) + "</div>"
            for f in exports
        ) or "<div>No exported videos yet.</div>"
    except Exception:
        export_html = "Export folder unavailable."

    status_color = "#16a34a" if watcher_state == "RUNNING" else "#f59e0b"

    return (
        "<section style='background:#111827;color:#f8fafc;padding:16px;"
        "border:1px solid #334155;border-radius:14px;margin:14px 0'>"
        "<h2>VideoEdit Live Monitor</h2>"
        "<div style='font-weight:bold;color:" + status_color + "'>"
        "Watcher: " + html.escape(watcher_state) + "</div>"
        "<div style='display:flex;gap:10px;flex-wrap:wrap;margin:14px 0'>"
        + "".join(
            "<div style='background:#1e293b;padding:12px;border-radius:9px;"
            "min-width:85px'><b>" + name + "</b><br><span style='font-size:23px'>"
            + html.escape(str(counts[name])) + "</span><br><small>files</small></div>"
            for name in ("Row", "Style", "Export")
        )
        + "</div><h3>Latest Export Videos</h3>"
        + export_html
        + "<h3>Watcher Log (latest 8 lines)</h3>"
        "<pre style='white-space:pre-wrap;overflow-wrap:anywhere;"
        "background:#020617;padding:10px;border-radius:8px;font-size:12px'>"
        + html.escape(log_text)
        + "</pre><small>Folder: "
        + html.escape(str(base))
        + "</small></section>"
    )
'''

class_anchor = "class Handler(BaseHTTPRequestHandler):"
if src.count(class_anchor) != 1:
    print("ERROR: Dashboard Handler class anchor not found.")
    raise SystemExit(3)

src = src.replace(class_anchor, helper + "\n\n" + class_anchor, 1)
src = src.replace(anchor, "{videoedit_dashboard_panel()}\n" + anchor, 1)

tmp = p.with_suffix(".py.dashboard_tmp")
tmp.write_text(src)
try:
    compile(src, str(p), "exec")
except Exception as e:
    tmp.unlink(missing_ok=True)
    print("ERROR: Python validation failed:", e)
    raise SystemExit(4)

tmp.replace(p)
print("Dashboard integration installed and Python syntax validated.")
PY

echo
echo "===== FINAL VALIDATION ====="
python -m py_compile "$MASTER" || {
  echo "Validation failed. Restoring backup..."
  cp -p "$BACKUP/master_before_videoedit_dashboard_$STAMP.py" "$MASTER"
  exit 1
}

grep -n "VIDEOEDIT_DASHBOARD_PANEL_V1" "$MASTER"
echo
echo "SUCCESS: VideoEdit monitor added to existing dashboard."
echo "Backup: $BACKUP/master_before_videoedit_dashboard_$STAMP.py"
echo "Restart the existing Termux Master Dashboard to load the changes."
