#!/data/data/com.termux/files/usr/bin/bash
set -u

TITLE="${1:?टाइटल दें}"
TOPIC="${2:-}"
SAFE=$(echo "$TITLE" | tr ' /' '__')

ROOT="$HOME/TermuxMaster"
LOG="$ROOT/logs/pipeline.log"
JOBDIR="$ROOT/output/$SAFE"
# TM_SCENE_RENDER_FINALIZER_V1
tm_scene_finalize() {
    _tm_rc=$?
    trap - EXIT
    if [ "$_tm_rc" -eq 0 ]; then
        echo "===== FINAL SCENE-BY-SCENE RENDER ====="
        python "$ROOT/scene_renderer.py" "$SAFE" "$JOBDIR" "$AI_OUT" || echo "WARNING: Scene render failed; existing pipeline output preserved."
    fi
    exit "$_tm_rc"
}
trap tm_scene_finalize EXIT
# END TM_SCENE_RENDER_FINALIZER_V1
AI_OUT="$HOME/AI_VIDEO_SYSTEM/output"

mkdir -p "$ROOT/logs" "$JOBDIR"

log() {
    echo "[$(date '+%F %T')] [$SAFE] $*" | tee -a "$LOG"
}

step() {
    local name="$1"
    shift
    local done_flag="$JOBDIR/.done_$name"
    local tmp="$JOBDIR/.out_$name.txt"

    if [ -f "$done_flag" ]; then
        log "SKIP $name (पहले से पूरा)"
        return 0
    fi

    log "START $name"

    if "$@" >"$tmp" 2>&1; then
        cat "$tmp" >>"$LOG"
        touch "$done_flag"
        log "OK $name"
    else
        cat "$tmp" >>"$LOG"
        log "FAIL $name"
        exit 1
    fi
}

SCRIPT_LOG="$JOBDIR/.out_script.txt"


# TM_SCENE_PIPELINE_SAFE_V2
PROJECT_DIR="$ROOT/input_projects/$SAFE"
if [ -d "$PROJECT_DIR" ]; then
    log "START Scene Planner"
    python "$ROOT/scene_planner.py" "$SAFE" || {
        log "FAIL Scene Planner"
        exit 1
    }

    PLAN="$ROOT/output/$SAFE/scene_plan.json"
    [ -s "$PLAN" ] || {
        log "FAIL: Scene Plan JSON missing"
        exit 1
    }

    export TM_PROJECT_ID="$SAFE"
    export TM_SCENE_PLAN="$PLAN"

    # Add scene outline to the existing script-generation topic.
    SCENE_CONTEXT=$(python - "$PLAN" <<'PYPLAN'
import json, sys
p = json.load(open(sys.argv[1], encoding="utf-8"))
for s in p.get("scenes", []):
    print("Scene {n}: {title}. {purpose}".format(
        n=s.get("scene", ""),
        title=s.get("title", ""),
        purpose=s.get("purpose", "")
    ))
PYPLAN
)
    if [ -n "$SCENE_CONTEXT" ]; then
        TOPIC="${TOPIC}
VIDEO SCENE OUTLINE:
${SCENE_CONTEXT}"
    fi

    log "Scene Plan ready: $PLAN"
fi
# END TM_SCENE_PIPELINE_SAFE_V2


if [ ! -f "$JOBDIR/.done_script" ]; then
    step script python "$HOME/AI_VIDEO_SYSTEM/scripts/ai_shorts_pro.py" "$TOPIC"

    VIDEO_SRC=$(sed -n 's/^VIDEO: //p' "$SCRIPT_LOG" | tail -1)
    THUMB_SRC=$(sed -n 's/^THUMBNAIL: //p' "$SCRIPT_LOG" | tail -1)

    if [ -z "$VIDEO_SRC" ] || [ ! -s "$VIDEO_SRC" ]; then
        log "FAIL: generated video path missing"
        exit 1
    fi

    if [ -z "$THUMB_SRC" ] || [ ! -s "$THUMB_SRC" ]; then
        log "FAIL: generated thumbnail missing"
        exit 1
    fi

    cp "$VIDEO_SRC" "$JOBDIR/video.mp4" || exit 1
    cp "$THUMB_SRC" "$JOBDIR/thumbnail.jpg" || exit 1

    cp "$HOME/AI_VIDEO_SYSTEM/voice/short_voice_ai.mp3" "$JOBDIR/voice.mp3" || exit 1
    cp "$AI_OUT/ai_captions.ass" "$JOBDIR/captions.ass" || exit 1
    cp "$AI_OUT/last_script.txt" "$JOBDIR/script.txt" || exit 1

    log "COLLECT exact video -> $JOBDIR"
else
    log "SKIP script and collect (पहले से पूरा)"
fi

if [ ! -s "$JOBDIR/video.mp4" ] || [ ! -s "$JOBDIR/captions.ass" ]; then
    log "FAIL: video या captions file missing"
    exit 1
fi

if [ ! -s "$JOBDIR/final.mp4" ]; then
    log "START caption-burn"

    if ffmpeg -nostdin -y -i "$JOBDIR/video.mp4" \
        -vf "ass=$JOBDIR/captions.ass" \
        -c:a copy "$JOBDIR/final.mp4" </dev/null >>"$LOG" 2>&1 \
        && [ -s "$JOBDIR/final.mp4" ]; then
        log "OK caption-burn"
    else
        log "FAIL caption-burn"
        exit 1
    fi
else
    log "SKIP caption-burn (final.mp4 पहले से है)"
fi

GALLERY="$HOME/storage/shared/Movies/AI_VIDEO"
mkdir -p "$GALLERY"

if [ ! -s "$JOBDIR/thumbnail.jpg" ]; then
    log "FAIL: thumbnail missing for Gallery"
    exit 1
fi

if cp -f "$JOBDIR/final.mp4" "$GALLERY/${SAFE}_final.mp4" &&
   cp -f "$JOBDIR/thumbnail.jpg" "$GALLERY/${SAFE}_thumbnail.jpg"; then
    log "GALLERY COPY OK -> $GALLERY"
else
    log "FAIL: Gallery copy"
    exit 1
fi

log "DONE $TITLE -> $JOBDIR/final.mp4"
