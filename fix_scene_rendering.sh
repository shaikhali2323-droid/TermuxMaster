#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail

ROOT="$HOME/TermuxMaster"
RUN="$ROOT/run.sh"
PLANNER="$ROOT/scene_planner.py"
RENDERER="$ROOT/scene_renderer.py"
ENGINE="$HOME/AI_VIDEO_SYSTEM/scripts/ai_shorts_pro.py"
STAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP="$ROOT/backups/scene_render_$STAMP"

mkdir -p "$BACKUP"
cp -a "$RUN" "$BACKUP/run.sh"
[ ! -f "$RENDERER" ] || cp -a "$RENDERER" "$BACKUP/scene_renderer.py"

rollback() {
    echo "ERROR: Installation failed. Restoring run.sh..."
    cp -a "$BACKUP/run.sh" "$RUN"
    exit 1
}
trap rollback ERR

[ -f "$RUN" ] || { echo "ERROR: run.sh missing"; exit 1; }
[ -f "$PLANNER" ] || { echo "ERROR: scene_planner.py missing"; exit 1; }
[ -f "$ENGINE" ] || { echo "ERROR: AI video engine missing"; exit 1; }
command -v ffmpeg >/dev/null || { echo "ERROR: ffmpeg missing"; exit 1; }
command -v ffprobe >/dev/null || { echo "ERROR: ffprobe missing"; exit 1; }

cat > "$RENDERER" <<'PY'
#!/usr/bin/env python3
import json, os, sys, shutil, subprocess
from pathlib import Path

if len(sys.argv) < 4:
    raise SystemExit("Usage: scene_renderer.py PROJECT JOBDIR AI_OUT")

project, jobdir, ai_out = sys.argv[1:4]
job = Path(jobdir)
ai = Path(ai_out)
planfile = job / "scene_plan.json"
if not planfile.is_file():
    raise SystemExit(f"Scene plan missing: {planfile}")

plan = json.loads(planfile.read_text(encoding="utf-8"))
scenes = plan.get("scenes") or []
scenes = [s for s in scenes if s.get("image") and Path(s["image"]).is_file()]
if not scenes:
    raise SystemExit("No valid scene images found.")

# Prefer the generated narration, not background music.
audio_files = []
for root in (job, ai):
    if root.exists():
        for p in root.rglob("*"):
            if p.is_file() and p.suffix.lower() in {
                ".mp3", ".m4a", ".wav", ".aac", ".ogg"
            }:
                if "music" not in p.name.lower() and "bgm" not in p.name.lower():
                    audio_files.append(p)

def audio_rank(p):
    n = p.name.lower()
    return (
        0 if any(k in n for k in ("voice", "natural", "narration", "speech")) else 1,
        0 if job in p.parents else 1,
        -p.stat().st_mtime
    )

audio_files.sort(key=audio_rank)
if not audio_files:
    raise SystemExit("Narration audio not found in job output or AI output.")

audio = audio_files[0]
probe = subprocess.check_output([
    "ffprobe", "-v", "error", "-show_entries",
    "format=duration", "-of", "default=noprint_wrappers=1:nokey=1",
    str(audio)
], text=True).strip()
audio_duration = float(probe)
if audio_duration <= 0:
    raise SystemExit("Narration audio has invalid duration.")

# Build a 30-second vertical short. Images are assigned equal scene intervals.
target = 30.0
per_scene = target / len(scenes)
cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
for scene in scenes:
    cmd += ["-loop", "1", "-framerate", "30", "-t",
            f"{per_scene:.4f}", "-i", str(Path(scene["image"]).resolve())]

audio_index = len(scenes)
cmd += ["-i", str(audio)]

filters = []
labels = []
for i in range(len(scenes)):
    label = f"v{i}"
    filters.append(
        f"[{i}:v]scale=720:1280:force_original_aspect_ratio=increase,"
        f"crop=720:1280,setsar=1,fps=30,"
        f"trim=duration={per_scene:.4f},setpts=PTS-STARTPTS[{label}]"
    )
    labels.append(f"[{label}]")

filters.append(
    "".join(labels) +
    f"concat=n={len(scenes)}:v=1:a=0[vbase]"
)

# Burn existing captions when available.
caption = next(
    (p for p in (job / "captions.ass", ai / "captions.ass") if p.is_file()),
    None
)
if caption:
    cp = str(caption.resolve()).replace("\\", "\\\\").replace(":", "\\:")
    cp = cp.replace("'", "\\'")
    filters.append(f"[vbase]subtitles=filename='{cp}'[vout]")
else:
    filters.append("[vbase]null[vout]")

tmp = job / "final_scene_render.tmp.mp4"
final = job / "final.mp4"
job.mkdir(parents=True, exist_ok=True)

# Adjust narration speed to fit 30 seconds; pad or trim only if necessary.
tempo = max(0.5, min(2.0, audio_duration / target))
audio_filter = f"atempo={tempo:.6f},apad,atrim=duration={target}"

cmd += [
    "-filter_complex", ";".join(filters),
    "-map", "[vout]", "-map", f"{audio_index}:a:0",
    "-af", audio_filter, "-t", str(target),
    "-r", "30", "-c:v", "libx264", "-preset", "veryfast",
    "-crf", "23", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-b:a", "128k",
    "-movflags", "+faststart", str(tmp)
]

print("Rendering scenes:", len(scenes))
print("Narration:", audio)
subprocess.run(cmd, check=True)
if not tmp.is_file() or tmp.stat().st_size < 10000:
    raise SystemExit("Rendered video failed validation.")
tmp.replace(final)

# Refresh thumbnail from the newly rendered video.
thumb = job / "thumbnail.jpg"
subprocess.run([
    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
    "-ss", "2", "-i", str(final), "-frames:v", "1",
    "-q:v", "3", str(thumb)
], check=True)

gallery = Path.home() / "storage/shared/Movies/AI_VIDEO"
gallery.mkdir(parents=True, exist_ok=True)
shutil.copy2(final, gallery / f"{project}_final.mp4")
if thumb.is_file():
    shutil.copy2(thumb, gallery / f"{project}_thumbnail.jpg")

print("SCENE RENDER PASS")
print("Final:", final)
print("Duration: 30 seconds")
print("Scenes:", len(scenes))
print("Gallery:", gallery / f"{project}_final.mp4")
PY

chmod +x "$RENDERER"

python - "$RUN" <<'PY'
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")
marker = "# TM_SCENE_RENDER_FINALIZER_V1"

if marker in s:
    print("Scene render finalizer already installed.")
else:
    if "TM_SCENE_PIPELINE_SAFE_V2" not in s:
        raise SystemExit("Existing Scene Planner integration marker missing; refusing unsafe patch.")

    lines = s.splitlines()
    idx = next((i for i, line in enumerate(lines)
                if line.strip().startswith("JOBDIR=")), None)
    if idx is None:
        raise SystemExit("JOBDIR assignment not found; refusing unsafe patch.")

    block = [
        marker,
        'tm_scene_finalize() {',
        '    _tm_rc=$?',
        '    trap - EXIT',
        '    if [ "$_tm_rc" -eq 0 ]; then',
        '        echo "===== FINAL SCENE-BY-SCENE RENDER ====="',
        '        python "$ROOT/scene_renderer.py" "$SAFE" "$JOBDIR" "$AI_OUT" || echo "WARNING: Scene render failed; existing pipeline output preserved."',
        '    fi',
        '    exit "$_tm_rc"',
        '}',
        'trap tm_scene_finalize EXIT',
        "# END TM_SCENE_RENDER_FINALIZER_V1"
    ]
    lines[idx + 1:idx + 1] = block
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("run.sh finalizer installed.")
PY

echo "===== VALIDATION ====="
bash -n "$RUN"
python -m py_compile "$ENGINE" "$PLANNER" "$RENDERER"
grep -q 'TM_SCENE_RENDER_FINALIZER_V1' "$RUN"
grep -q 'TM_SCENE_PIPELINE_SAFE_V2' "$RUN"

trap - ERR
echo
echo "=========================================="
echo "SCENE-BY-SCENE RENDERING INSTALLED"
echo "Backup: $BACKUP"
echo "Existing engine preserved."
echo "No video started during installation."
echo "=========================================="
