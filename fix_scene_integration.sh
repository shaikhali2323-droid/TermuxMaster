#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail

ROOT="$HOME/TermuxMaster"
RUN="$ROOT/run.sh"
ENGINE="$HOME/AI_VIDEO_SYSTEM/scripts/ai_shorts_pro.py"
PLANNER="$ROOT/scene_planner.py"
BACKUP="$ROOT/backups/scene_fix_$(date +%Y%m%d_%H%M%S)"

mkdir -p "$BACKUP"

for f in "$RUN" "$ENGINE" "$PLANNER"; do
    [ -s "$f" ] || { echo "Missing: $f"; exit 1; }
done

cp -p "$RUN" "$BACKUP/run.sh"
cp -p "$ENGINE" "$BACKUP/ai_shorts_pro.py"

rollback() {
    echo "ERROR: Restoring original run.sh and engine."
    cp -p "$BACKUP/run.sh" "$RUN"
    cp -p "$BACKUP/ai_shorts_pro.py" "$ENGINE"
}
trap rollback ERR

python - <<'PY'
from pathlib import Path
import os

p = Path.home() / "TermuxMaster" / "run.sh"
s = p.read_text(encoding="utf-8")

marker = "# TM_SCENE_PIPELINE_SAFE_V2"
if marker in s:
    print("Safe integration already installed.")
    raise SystemExit(0)

anchor = 'if [ ! -f "$JOBDIR/.done_script" ]; then'
if s.count(anchor) != 1:
    raise SystemExit("Could not uniquely locate run.sh script stage.")

block = r'''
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

'''

s = s.replace(anchor, block + "\n" + anchor, 1)
p.write_text(s, encoding="utf-8")
print("run.sh safely patched.")
PY

echo "===== VALIDATION ====="
bash -n "$RUN"
python -m py_compile "$ENGINE" "$PLANNER"

grep -q 'TM_SCENE_PIPELINE_SAFE_V2' "$RUN"
grep -q 'TM_SCENE_PIPELINE_V1' "$ENGINE" && {
    echo "Unexpected old engine patch marker detected."
    exit 1
} || true

echo
echo "===== SCENE PLAN TEST ====="
python "$PLANNER" "Childern_story_in_marathi"

python - <<'PY'
import json
from pathlib import Path

p = Path.home() / "TermuxMaster/output/Childern_story_in_marathi/scene_plan.json"
d = json.loads(p.read_text(encoding="utf-8"))
assert d["scenes"], "No scenes generated"
assert all(Path(x["image"]).is_file() for x in d["scenes"]), \
    "Missing image referenced by scene plan"
print("PASS: Scene Plan JSON and image paths verified.")
print("Scenes:", len(d["scenes"]))
PY

trap - ERR

echo
echo "========================================"
echo "SAFE SCENE INTEGRATION INSTALLED"
echo "Backup: $BACKUP"
echo "run.sh: syntax OK"
echo "ai_shorts_pro.py: syntax OK"
echo "Video was NOT started."
echo "========================================"
