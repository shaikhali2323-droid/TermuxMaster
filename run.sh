#!/data/data/com.termux/files/usr/bin/bash
# Usage: ./run.sh "टाइटल" "टॉपिक"
set -u
TITLE="${1:?टाइटल दें}"
TOPIC="${2:-}"
SAFE=$(echo "$TITLE" | tr ' /' '__')
ROOT="$HOME/TermuxMaster"
LOG="$ROOT/logs/pipeline.log"
JOBDIR="$ROOT/output/$SAFE"
mkdir -p "$ROOT/logs" "$JOBDIR"

log() { echo "[$(date '+%F %T')] [$SAFE] $*" | tee -a "$LOG"; }

step() {
  local name="$1"; shift
  local done_flag="$JOBDIR/.done_$name"
  local tmp="$JOBDIR/.out_$name.txt"
  if [ -f "$done_flag" ]; then log "SKIP  $name (पहले से पूरा)"; return 0; fi
  log "START $name"
  # exit code और output दोनों जाँचें: ERROR/Traceback हो तो भी फ़ेल
  if "$@" >"$tmp" 2>&1 && ! grep -qiE "ERROR|Traceback|can't open" "$tmp"; then
    cat "$tmp" >>"$LOG"; touch "$done_flag"; log "OK    $name"
  else
    cat "$tmp" >>"$LOG"; log "FAIL  $name, पूरा विवरण: tail -50 $LOG"; exit 1
  fi
}


# script step के बाद नई बनी video/thumbnail को job folder में लाएँ
collect_output() {
  local src="$HOME/AI_VIDEO_SYSTEM/output"
  local latest_mp4=$(ls -t "$src"/*.mp4 2>/dev/null | head -1)
  local latest_jpg=$(ls -t "$src"/*_thumbnail.jpg 2>/dev/null | head -1)
  [ -n "$latest_mp4" ] && cp "$latest_mp4" "$JOBDIR/video.mp4"
  [ -n "$latest_jpg" ] && cp "$latest_jpg" "$JOBDIR/thumbnail.jpg"
  cp "$HOME/AI_VIDEO_SYSTEM/voice/short_voice_ai.mp3" "$JOBDIR/voice.mp3" 2>/dev/null
  cp "$HOME/AI_VIDEO_SYSTEM/output/ai_captions.ass" "$JOBDIR/captions.ass" 2>/dev/null
  cp "$HOME/AI_VIDEO_SYSTEM/output/last_script.txt" "$JOBDIR/script.txt" 2>/dev/null
  log "COLLECT output -> $JOBDIR"
}

# ---- Steps (जिनकी फ़ाइल नहीं मिली, वे बंद हैं) ----
step script python "$HOME/AI_VIDEO_SYSTEM/scripts/ai_shorts_pro.py" "$TOPIC"
collect_output
# step voice   python "$HOME/HindiTTS/tts.py" --input "$JOBDIR/script.txt" --out "$JOBDIR/voice.wav"
# step video   python "$HOME/AI-Video-Studio/render.py" --out "$JOBDIR/video.mp4"
# step caption "$HOME/whisper.cpp/build/bin/whisper-cli" -f "$JOBDIR/voice.wav" -of "$JOBDIR/caption"

# caption burn-in: video पर captions लगाएँ (audio वही रहेगा)
if [ ! -f "$JOBDIR/final.mp4" ]; then
  log "START caption-burn"
  if ffmpeg -y -i "$JOBDIR/video.mp4" -vf "ass=$JOBDIR/captions.ass" -c:a copy "$JOBDIR/final.mp4" >>"$LOG" 2>&1 && [ -s "$JOBDIR/final.mp4" ]; then
    log "OK    caption-burn"
  else
    log "FAIL  caption-burn"; exit 1
  fi
else
  log "SKIP  caption-burn (final.mp4 पहले से है)"
fi

log "DONE  $TITLE -> $JOBDIR/final.mp4"
