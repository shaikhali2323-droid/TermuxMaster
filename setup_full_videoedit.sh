#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail

VE="$HOME/VideoEdit"
SHARED="$HOME/storage/shared/VideoEdit"
TM="$HOME/TermuxMaster"
STAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP="$TM/backups/full_videoedit_$STAMP"

mkdir -p "$BACKUP" "$SHARED"/{Row,Style,Export}
[ ! -f "$VE/videoedit_ai_bridge.py" ] || cp -a "$VE/videoedit_ai_bridge.py" "$BACKUP/"
[ ! -f "$VE/auto_edit_integrated.py" ] || cp -a "$VE/auto_edit_integrated.py" "$BACKUP/"

command -v python >/dev/null || { echo "Python missing"; exit 1; }
command -v ffmpeg >/dev/null || { echo "FFmpeg missing. Install with: pkg install ffmpeg"; exit 1; }
command -v ffprobe >/dev/null || { echo "FFprobe missing"; exit 1; }

cat > "$VE/full_auto_editor.py" <<'PY'
#!/usr/bin/env python3
import json, subprocess, shutil, sys, time
from pathlib import Path

HOME = Path.home()
BASE = HOME / "storage/shared/VideoEdit"
ROW, STYLE, EXPORT = [BASE / x for x in ("Row", "Style", "Export")]
WORK = HOME / "VideoEdit" / "render_work"
LOG = HOME / "TermuxMaster/logs/full_videoedit.log"
REPORT = HOME / "TermuxMaster/reports/full_videoedit_report.json"

VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".3gp", ".avi"}
IMAGE = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
AUDIO = {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac"}
TOTAL = 30.0
FPS = 30

def log(msg):
    line = time.strftime("[%Y-%m-%d %H:%M:%S] ") + str(msg)
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

def run(cmd):
    subprocess.run(cmd, check=True)

def duration(path):
    x = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ], text=True).strip()
    return float(x)

def main():
    for folder in (ROW, STYLE, EXPORT, WORK):
        folder.mkdir(parents=True, exist_ok=True)

    media = sorted(
        p for p in ROW.rglob("*")
        if p.is_file() and p.suffix.lower() in VIDEO | IMAGE
    )
    audio = sorted(
        p for p in ROW.rglob("*")
        if p.is_file() and p.suffix.lower() in AUDIO
    )

    style_files = sorted(p.name for p in STYLE.rglob("*") if p.is_file())
    log(f"ROW visual assets: {len(media)}")
    log(f"ROW audio assets: {len(audio)}")
    log(f"STYLE assets detected: {style_files}")

    if not media:
        raise SystemExit(
            "No photos/videos in Row. Add JPG/PNG/MP4/MOV files to "
            "Phone Storage/VideoEdit/Row and run again."
        )

    # Create a fresh temporary render workspace; never delete user media.
    for p in WORK.glob("clip_*.mp4"):
        p.unlink()
    clips = []
    per = TOTAL / len(media)

    for i, src in enumerate(media):
        out = WORK / f"clip_{i:03d}.mp4"
        log(f"Preparing scene {i+1}/{len(media)}: {src.name}")

        common = (
            "scale=720:1280:force_original_aspect_ratio=increase,"
            "crop=720:1280,setsar=1,fps=30,format=yuv420p"
        )
        fade = (
            f"{common},"
            f"fade=t=in:st=0:d=0.35,"
            f"fade=t=out:st={max(0, per-0.35):.3f}:d=0.35"
        )

        if src.suffix.lower() in IMAGE:
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-loop", "1", "-framerate", str(FPS), "-t", f"{per:.4f}",
                "-i", str(src), "-vf", fade,
                "-an", "-c:v", "libx264", "-preset", "ultrafast",
                "-crf", "23", "-t", f"{per:.4f}", "-r", str(FPS),
                "-movflags", "+faststart", str(out)
            ]
        else:
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-stream_loop", "-1", "-i", str(src),
                "-vf", fade, "-an",
                "-t", f"{per:.4f}", "-c:v", "libx264",
                "-preset", "ultrafast", "-crf", "23",
                "-r", str(FPS), "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", str(out)
            ]

        run(cmd)
        if not out.exists() or out.stat().st_size < 1000:
            raise RuntimeError(f"Scene render failed: {src.name}")
        clips.append(out)

    concat_file = WORK / "concat.txt"
    concat_file.write_text(
        "".join("file '" + str(p.resolve()).replace("'", "'\\''") + "'\n"
                for p in clips),
        encoding="utf-8"
    )

    silent = WORK / "joined_silent.mp4"
    run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-an", "-c:v", "libx264", "-preset", "ultrafast",
        "-crf", "23", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-t", str(TOTAL), str(silent)
    ])

    # Add the first available Row audio track, or retain silent video.
    final = EXPORT / f"VideoEdit_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
    if audio:
        track = audio[0]
        log(f"Adding audio: {track.name}")
        run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(silent), "-stream_loop", "-1", "-i", str(track),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-af", "atrim=duration=30,afade=t=out:st=28:d=2",
            "-c:a", "aac", "-b:a", "128k", "-t", "30",
            "-movflags", "+faststart", str(final)
        ])
    else:
        log("No Row audio found; exporting video without added soundtrack.")
        shutil.copy2(silent, final)

    # Validate the actual exported file.
    seconds = duration(final)
    if abs(seconds - TOTAL) > 0.15:
        raise RuntimeError(f"Duration validation failed: {seconds:.3f}s")

    probe = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-show_format",
        "-of", "json", str(final)
    ], text=True))
    video_stream = next(
        (s for s in probe["streams"] if s.get("codec_type") == "video"), None
    )
    if not video_stream or video_stream.get("width") != 720 or video_stream.get("height") != 1280:
        raise RuntimeError("720x1280 video validation failed.")

    # Thumbnail
    thumb = final.with_suffix(".jpg")
    run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-ss", "2", "-i", str(final), "-frames:v", "1", str(thumb)
    ])

    report = {
        "status": "PASS",
        "video": str(final),
        "thumbnail": str(thumb),
        "duration_seconds": seconds,
        "resolution": "720x1280",
        "scenes": len(clips),
        "source_files": [str(p) for p in media],
        "audio": str(audio[0]) if audio else None,
        "style_files_detected": style_files,
        "note": "Unknown style assets are detected but not executed as code."
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")

    log("FULL AUTO EDIT PASS")
    log(f"VIDEO: {final}")
    log(f"SIZE: {final.stat().st_size} bytes")
    log(f"DURATION: {seconds:.3f}s")
    log(f"SCENES: {len(clips)}")
    print("\nSUCCESS: Video rendered and verified.")
    print("VIDEO:", final)
    print("THUMBNAIL:", thumb)
    print("REPORT:", REPORT)

if __name__ == "__main__":
    main()
PY

cat > "$VE/run_full_auto_edit.sh" <<'SH'
#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail
python "$HOME/VideoEdit/full_auto_editor.py"
SH

chmod +x "$VE/full_auto_editor.py" "$VE/run_full_auto_edit.sh"
python -m py_compile "$VE/full_auto_editor.py"

echo
echo "===== STARTING FULL ROW MEDIA EDIT ====="
"$VE/run_full_auto_edit.sh"

echo
echo "===== INSTALL + RENDER COMPLETE ====="
echo "Backup: $BACKUP"
echo "Export: $SHARED/Export"
echo "Report: $TM/reports/full_videoedit_report.json"
