#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail

VE="$HOME/VideoEdit"
SHARED="$HOME/storage/shared/VideoEdit"
TM="$HOME/TermuxMaster"
AI="$HOME/AI_VIDEO_SYSTEM"
STAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP="$TM/backups/videoedit_bridge_$STAMP"

mkdir -p "$BACKUP" "$SHARED"/{Row,Style,Export}

for f in auto_watch.py auto_edit_integrated.py auto_finish.py style_analyzer.py auto_cut.py; do
    [ ! -f "$VE/$f" ] || cp -a "$VE/$f" "$BACKUP/"
done
[ ! -f "$TM/master.py" ] || cp -a "$TM/master.py" "$BACKUP/"

cat > "$VE/videoedit_ai_bridge.py" <<'PY'
#!/usr/bin/env python3
import os, json, shutil, subprocess, sys
from pathlib import Path
from datetime import datetime

HOME = Path.home()
VE = HOME / "VideoEdit"
SHARED = HOME / "storage/shared/VideoEdit"
ROW, STYLE, EXPORT = [SHARED / x for x in ("Row", "Style", "Export")]
TM = HOME / "TermuxMaster"
AI = HOME / "AI_VIDEO_SYSTEM"
LOG = TM / "logs/videoedit_bridge.log"
LOG.parent.mkdir(parents=True, exist_ok=True)

def log(msg):
    line = f"[{datetime.now().isoformat(timespec='seconds')}] {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

def media_count(folder):
    return len([p for p in folder.rglob("*") if p.is_file()
                and p.suffix.lower() in
                {".mp4",".mov",".mkv",".webm",".jpg",".jpeg",".png",".webp",".mp3",".wav",".m4a"}])

def main():
    for d in (ROW, STYLE, EXPORT):
        d.mkdir(parents=True, exist_ok=True)

    print("\n===== VIDEOEDIT + AI BRIDGE =====")
    print("ROW:", media_count(ROW), "media files")
    print("STYLE:", media_count(STYLE), "media files")
    print("EXPORT:", media_count(EXPORT), "media files")

    # Keep the legacy watcher available and untouched.
    watcher = VE / "auto_watch.py"
    if watcher.exists():
        log("Legacy watcher detected; original script preserved.")
    else:
        log("Legacy watcher not found.")

    # Publish already completed AI outputs into the shared Export folder.
    output = TM / "output"
    copied = 0
    if output.exists():
        for video in output.glob("*/final.mp4"):
            if video.is_file() and video.stat().st_size > 10000:
                dest = EXPORT / f"{video.parent.name}_AI.mp4"
                if not dest.exists() or dest.stat().st_mtime < video.stat().st_mtime:
                    shutil.copy2(video, dest)
                    copied += 1
                    log(f"Published AI output: {dest.name}")

    # Make legacy Export videos visible in the AI system's shared intake.
    intake = AI / "assets/videoedit_export"
    intake.mkdir(parents=True, exist_ok=True)
    imported = 0
    for video in EXPORT.glob("*"):
        if video.is_file() and video.suffix.lower() in {".mp4",".mov",".mkv",".webm"}:
            dest = intake / video.name
            if not dest.exists() or dest.stat().st_mtime < video.stat().st_mtime:
                shutil.copy2(video, dest)
                imported += 1

    report = {
        "updated": datetime.now().isoformat(),
        "row_files": media_count(ROW),
        "style_files": media_count(STYLE),
        "export_files": media_count(EXPORT),
        "ai_outputs_published": copied,
        "legacy_exports_imported": imported,
        "legacy_scripts_preserved": True,
        "style_application": "Not guessed; existing style assets preserved."
    }
    report_path = TM / "reports/videoedit_bridge_status.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    log(f"Bridge sync complete. AI outputs published={copied}, exports imported={imported}")
    print("\nBRIDGE SYNC COMPLETE")
    print("AI output -> VideoEdit/Export")
    print("VideoEdit/Export -> AI intake")
    print("Status:", report_path)

if __name__ == "__main__":
    main()
PY

chmod +x "$VE/videoedit_ai_bridge.py"

cat > "$VE/videoedit_ai_sync.sh" <<'SH'
#!/data/data/com.termux/files/usr/bin/bash
set -e
python "$HOME/VideoEdit/videoedit_ai_bridge.py"
SH
chmod +x "$VE/videoedit_ai_sync.sh"

python -m py_compile "$VE/videoedit_ai_bridge.py"
python "$VE/videoedit_ai_bridge.py"

echo
echo "===== INSTALLATION COMPLETE ====="
echo "Backup: $BACKUP"
echo "Bridge: $VE/videoedit_ai_bridge.py"
echo "Sync: $VE/videoedit_ai_sync.sh"
echo "Legacy scripts were not modified."
