#!/data/data/com.termux/files/usr/bin/bash
# videos.csv फ़ॉर्मेट: title,topic  (पहली लाइन header)
CSV="$HOME/TermuxMaster/videos.csv"
[ -f "$CSV" ] || { echo "videos.csv नहीं मिली"; exit 1; }
tail -n +2 "$CSV" | while IFS=, read -r title topic; do
  [ -z "$title" ] && continue
  "$HOME/TermuxMaster/run.sh" "$title" "$topic" || echo "आगे बढ़ रहे हैं, यह job छूटा: $title"
done
