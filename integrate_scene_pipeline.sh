#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail

ROOT="$HOME/TermuxMaster"
ENGINE="$HOME/AI_VIDEO_SYSTEM/scripts/ai_shorts_pro.py"
RUN="$ROOT/run.sh"
PLANNER="$ROOT/scene_planner.py"
PROJECT="Childern_story_in_marathi"
BACKUP="$ROOT/backups/scene_pipeline_$(date +%Y%m%d_%H%M%S)"

echo "===== SCENE PIPELINE INTEGRATION ====="

for f in "$RUN" "$ENGINE" "$PLANNER"; do
    [ -s "$f" ] || {
        echo "ERROR: Required file missing: $f"
        exit 1
    }
done

mkdir -p "$BACKUP"
cp -p "$RUN" "$BACKUP/run.sh"
cp -p "$ENGINE" "$BACKUP/ai_shorts_pro.py"
cp -p "$PLANNER" "$BACKUP/scene_planner.py"

export ROOT ENGINE RUN PLANNER PROJECT BACKUP

if ! python - <<'PY'
import os
from pathlib import Path

run = Path(os.environ["RUN"])
engine = Path(os.environ["ENGINE"])

r = run.read_text(encoding="utf-8")
e = engine.read_text(encoding="utf-8")

run_anchor = 'if [ ! -f "$JOBDIR/.done_script" ]; then'
engine_anchor = 'if _tm_project_images:'

if run_anchor not in r:
    raise SystemExit("PATCH ERROR: run.sh integration anchor not found")
if engine_anchor not in e:
    raise SystemExit("PATCH ERROR: engine image hook not found")

if "TM_SCENE_PIPELINE_V1" in r or "TM_SCENE_PIPELINE_V1" in e:
    print("Integration marker already exists; no duplicate patch.")
    raise SystemExit(0)

run_block = r'''
# TM_SCENE_PIPELINE_V1
PROJECT_DIR="$ROOT/input_projects/$SAFE"
if [ -d "$PROJECT_DIR" ]; then
    log "START Scene Planner"
    python "$ROOT/scene_planner.py" "$SAFE" || {
        log "FAIL Scene Planner"
        exit 1
    }
    export TM_PROJECT_ID="$SAFE"
    export TM_SCENE_PLAN="$ROOT/output/$SAFE/scene_plan.json"

    if [ -z "$TOPIC" ]; then
        TOPIC=$(python -c '
import json,sys
p=sys.argv[1]
try:
 print(json.load(open(p,encoding="utf-8")).get("topic",""))
except Exception:
 print("")
' "$PROJECT_DIR/manifest.json")
    fi
    log "Scene Plan connected: $TM_SCENE_PLAN"
fi
# END TM_SCENE_PIPELINE_V1

'''

r = r.replace(run_anchor, run_block + run_anchor, 1)

engine_block = r'''
# TM_SCENE_PIPELINE_V1: feed planned project assets and narration
try:
    import os as _tm_os
    import json as _tm_json
    from pathlib import Path as _tm_Path

    _tm_plan_file = _tm_os.environ.get("TM_SCENE_PLAN", "")
    if _tm_plan_file and _tm_Path(_tm_plan_file).is_file():
        _tm_plan = _tm_json.loads(
            _tm_Path(_tm_plan_file).read_text(encoding="utf-8")
        )
        _tm_scene_images = []
        _tm_scene_context = []

        for _tm_scene in _tm_plan.get("scenes", []):
            _tm_img = _tm_Path(_tm_scene.get("image", ""))
            if _tm_img.is_file() and _tm_img not in _tm_scene_images:
                _tm_scene_images.append(_tm_img)

            _tm_scene_context.append(
                "Scene {n}: {title}\nPurpose: {purpose}\n"
                "Marathi narration: {narration}\nCaption: {caption}".format(
                    n=_tm_scene.get("scene", ""),
                    title=_tm_scene.get("title", ""),
                    purpose=_tm_scene.get("purpose", ""),
                    narration=_tm_scene.get("narration_mr", ""),
                    caption=_tm_scene.get("caption_mr", "")
                )
            )

        if _tm_scene_images:
            _tm_project_images = _tm_scene_images

        _tm_existing_parts = globals().get("_tm_text_parts", [])
        if not isinstance(_tm_existing_parts, list):
            _tm_existing_parts = []
        _tm_text_parts = list(_tm_existing_parts)

        if _tm_scene_context:
            _tm_text_parts.append(
                "PROJECT SCENE PLAN:\n" + "\n\n".join(_tm_scene_context)
            )

        print("SCENE PLAN CONNECTED:",
              len(_tm_scene_images), "planned images;",
              len(_tm_scene_context), "scenes")
except Exception as _tm_plan_error:
    raise RuntimeError(
        "Scene Plan integration failed: " + str(_tm_plan_error)
    )

'''

e = e.replace(engine_anchor, engine_block + engine_anchor, 1)

run.write_text(r, encoding="utf-8")
engine.write_text(e, encoding="utf-8")
print("Both integration patches applied.")
PY
then
    echo "PATCH FAILED - restoring backup"
    cp -p "$BACKUP/run.sh" "$RUN"
    cp -p "$BACKUP/ai_shorts_pro.py" "$ENGINE"
    exit 1
fi

rollback() {
    echo "Validation failed. Restoring original files..."
    cp -p "$BACKUP/run.sh" "$RUN"
    cp -p "$BACKUP/ai_shorts_pro.py" "$ENGINE"
}
trap rollback ERR

echo
echo "===== PYTHON VALIDATION ====="
python -m py_compile "$ENGINE" "$PLANNER"

echo
echo "===== SHELL VALIDATION ====="
bash -n "$RUN"

echo
echo "===== PLANNER VALIDATION ====="
python "$PLANNER" "$PROJECT"

PLAN="$ROOT/output/$PROJECT/scene_plan.json"
[ -s "$PLAN" ]

echo
echo "===== INTEGRATION CHECK ====="
grep -q 'TM_SCENE_PIPELINE_V1' "$RUN"
grep -q 'TM_SCENE_PIPELINE_V1' "$ENGINE"
python - "$PLAN" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1])
d=json.loads(p.read_text(encoding="utf-8"))
assert d.get("scenes"), "No scenes in plan"
assert all(Path(s["image"]).is_file() for s in d["scenes"]), \
       "A planned scene image is missing"
print("Project:", d["project"])
print("Scenes:", len(d["scenes"]))
print("Images:", d["image_count"])
print("All planned image paths verified.")
PY

trap - ERR

echo
echo "======================================"
echo "SCENE PIPELINE INTEGRATION SUCCESS"
echo "Backup: $BACKUP"
echo "Planner: $PLAN"
echo "Engine: $ENGINE"
echo "Pipeline: $RUN"
echo "======================================"
echo "Existing video pipeline has not been executed."
