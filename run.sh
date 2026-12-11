#!/data/data/com.termux/files/usr/bin/bash
# Usage: ./run.sh "टाइटल" "स्क्रिप्ट/टॉपिक"
# हर step log में लिखा जाता है। कोई step फ़ेल हो तो वहीं रुक जाता है।
# जो step पहले पूरा हो चुका है, दोबारा चलने पर उसे छोड़ दिया जाता है।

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
  if [ -f "$done_flag" ]; then log "SKIP  $name (पहले से पूरा)"; return 0; fi
  log "START $name"
  if "$@" >>"$LOG" 2>&1; then
    touch "$done_flag"; log "OK    $name"
  else
    log "FAIL  $name, विवरण के लिए: tail -50 $LOG"; exit 1
  fi
}

# ---- हर step की असली कमांड यहाँ रखें (नीचे के उदाहरण बदलें) ----
step script  python "$HOME/AI_VIDEO_SYSTEM/scripts/ai_shorts_pro.py" --topic "$TOPIC" --out "$JOBDIR"
step voice   python "$HOME/HindiTTS/tts.py" --input "$JOBDIR/script.txt" --out "$JOBDIR/voice.wav"
step video   python "$HOME/AI-Video-Studio/render.py" --out "$JOBDIR/video.mp4"
step caption "$HOME/whisper.cpp/build/bin/whisper-cli" -f "$JOBDIR/voice.wav" -of "$JOBDIR/caption"

log "DONE  $TITLE"
