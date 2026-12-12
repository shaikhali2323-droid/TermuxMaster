from pathlib import Path
from datetime import datetime
import ast
import py_compile
import shutil
import re
import sys

HOME = Path.home()
ROOT = HOME / "TermuxMaster"
MASTER = ROOT / "master.py"
MODULE = ROOT / "advanced_input_manager.py"
ENGINE = HOME / "AI_VIDEO_SYSTEM/scripts/ai_shorts_pro.py"

FILES = [MASTER, MODULE, ENGINE]
for f in FILES:
    if not f.is_file():
        raise SystemExit(f"SAFETY STOP: Required file missing: {f}")

master = MASTER.read_text(encoding="utf-8")
module = MODULE.read_text(encoding="utf-8")
engine = ENGINE.read_text(encoding="utf-8")

if "TM_ADVANCED_INPUT_MANAGER_V1" not in master or \
   "TM_ADVANCED_INPUT_MANAGER_V1" not in module:
    raise SystemExit("SAFETY STOP: Advanced Input Manager installation not detected.")

if "TM_INPUT_PIPELINE_V1" in engine:
    raise SystemExit("Integration already present. No duplicate patch made.")

# Confirm the engine structure before editing.
engine_anchor = "import auto_shorts as old"
if engine.count(engine_anchor) != 1:
    raise SystemExit("SAFETY STOP: ai_shorts_pro.py import structure changed.")

if 'if action == "job_start":' not in master:
    raise SystemExit("SAFETY STOP: Dashboard job route not found.")

if "def job_is_running(" not in master or "def video_jobs(" not in master:
    raise SystemExit("SAFETY STOP: Existing job safety functions not found.")

stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup = ROOT / "backups" / f"input_pipeline_{stamp}"
backup.mkdir(parents=True, exist_ok=False)

originals = {f: f.read_bytes() for f in FILES}
for f in FILES:
    shutil.copy2(f, backup / f.name)

engine_addon = r'''

# TM_INPUT_PIPELINE_V1
# Project-specific inputs are used only when TM_INPUT_MANIFEST is set.
import json as _tm_json
import shutil as _tm_shutil
from pathlib import Path as _tm_Path

_tm_manifest_path = os.environ.get("TM_INPUT_MANIFEST", "")
_tm_manifest = None
_tm_project_images = []

if _tm_manifest_path:
    _tm_manifest_file = _tm_Path(_tm_manifest_path).resolve()
    _tm_projects_root = (_tm_Path.home() / "TermuxMaster" / "input_projects").resolve()

    if _tm_projects_root not in _tm_manifest_file.parents:
        raise RuntimeError("Input manifest path is outside input_projects.")

    if not _tm_manifest_file.is_file():
        raise RuntimeError("Input project manifest not found.")

    _tm_manifest = _tm_json.loads(
        _tm_manifest_file.read_text(encoding="utf-8")
    )

    _tm_project_dir = _tm_manifest_file.parent
    _tm_cache = (
        _tm_Path.home() / "AI_VIDEO_SYSTEM" / "assets" /
        "project_inputs" / _tm_manifest_file.parent.name
    )
    _tm_cache.mkdir(parents=True, exist_ok=True)

    _tm_text_parts = []
    _tm_image_sources = []

    for _tm_item in _tm_manifest.get("files", []):
        _tm_rel = _tm_Path(_tm_item.get("path", ""))
        if _tm_rel.is_absolute() or ".." in _tm_rel.parts:
            continue

        _tm_file = (_tm_project_dir / _tm_rel).resolve()
        if _tm_project_dir.resolve() not in _tm_file.parents:
            continue
        if not _tm_file.is_file():
            continue

        if _tm_item.get("type") == "image":
            _tm_image_sources.append(_tm_file)
        elif _tm_item.get("type") == "text" and _tm_file.suffix.lower() in (".txt", ".md"):
            try:
                _tm_text_parts.append(
                    _tm_file.read_text(encoding="utf-8", errors="replace")[:12000]
                )
            except Exception:
                pass

    # Normalize uploaded images into a project-specific cache.
    for _tm_index, _tm_source in enumerate(_tm_image_sources):
        try:
            from PIL import Image as _tm_Image
            with _tm_Image.open(_tm_source) as _tm_im:
                _tm_im = _tm_im.convert("RGB")
                _tm_dest = _tm_cache / f"input_{_tm_index:03d}.jpg"
                _tm_im.save(_tm_dest, "JPEG", quality=92)
                _tm_project_images.append(_tm_dest)
        except Exception as _tm_exc:
            print("INPUT IMAGE SKIPPED:", _tm_source.name, str(_tm_exc))

    if _tm_project_images:
        def _tm_get_project_images(topic):
            print("INPUT MANIFEST: project images selected:",
                  len(_tm_project_images))
            return list(_tm_project_images)
        old.get_images = _tm_get_project_images

    if _tm_text_parts:
        _tm_original_make_script = old.make_script
        _tm_context = "\n\n".join(_tm_text_parts)[:20000]

        def _tm_make_script_with_context(topic):
            combined = (
                str(topic) +
                "\n\nUSER PROVIDED PROJECT MATERIAL:\n" +
                _tm_context +
                "\n\nUse this material as source context. Create an original "
                "script suitable for the requested video."
            )
            return _tm_original_make_script(combined)

        old.make_script = _tm_make_script_with_context

    print("INPUT PROJECT:", _tm_manifest.get("project"))
    print("INPUT IMAGES:", len(_tm_project_images))
    print("INPUT TEXT FILES:", len(_tm_text_parts))
# END TM_INPUT_PIPELINE_V1

'''

new_engine = engine.replace(
    engine_anchor,
    engine_anchor + "\n" + engine_addon,
    1
)

# Add a project launch form to the existing upload panel.
form_anchor = "</form>"
start_form = r'''
<form method="get" action="/">
<input type="hidden" name="action" value="input_start">
<label>Uploaded project वापरून video तयार करा</label><br>
<input name="project" required maxlength="50"
 pattern="[A-Za-z0-9_-]+"
 placeholder="Project ID"
 style="width:95%;padding:10px;margin:7px 0"><br>
<button type="submit" style="padding:12px 18px">
Generate Video From This Project
</button>
</form>
'''
if module.count(form_anchor) != 1:
    raise SystemExit("SAFETY STOP: Upload form structure changed.")
new_module = module.replace(form_anchor, form_anchor + start_form, 1)

# Add a Dashboard GET action. It uses the existing start_video_job()
# so the normal run.sh workflow remains the entry point.
route_code = r'''if action == "input_start":
            project = params.get("project", [""])[0].strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,50}", project):
                message = "Invalid project ID."
            else:
                manifest = ROOT / "input_projects" / project / "manifest.json"
                if not manifest.is_file():
                    message = "Project manifest not found."
                else:
                    try:
                        import json as _tm_route_json
                        data = _tm_route_json.loads(
                            manifest.read_text(encoding="utf-8")
                        )
                        project_topic = str(data.get("topic", "")).strip()
                        if not project_topic:
                            message = "Project topic is empty."
                        elif any(job_is_running(n) for n, _ in video_jobs()):
                            message = "Another video job is running. Wait until it finishes."
                        else:
                            previous = os.environ.get("TM_INPUT_MANIFEST")
                            os.environ["TM_INPUT_MANIFEST"] = str(manifest.resolve())
                            try:
                                message = start_video_job(project, project_topic)
                            finally:
                                if previous is None:
                                    os.environ.pop("TM_INPUT_MANIFEST", None)
                                else:
                                    os.environ["TM_INPUT_MANIFEST"] = previous
                    except Exception as exc:
                        message = "Project start error: " + str(exc)
        elif action == "job_start":'''

new_master = master.replace(
    'if action == "job_start":',
    route_code,
    1
)

# Verify that every intended change was made exactly once.
if new_engine == engine or new_module == module or new_master == master:
    raise SystemExit("SAFETY STOP: One or more patches were not applied.")

try:
    # Write all changes.
    ENGINE.write_text(new_engine, encoding="utf-8")
    MODULE.write_text(new_module, encoding="utf-8")
    MASTER.write_text(new_master, encoding="utf-8")

    # Syntax validation.
    for f in FILES:
        py_compile.compile(str(f), doraise=True)

    ast.parse(MASTER.read_text(encoding="utf-8"))
    ast.parse(MODULE.read_text(encoding="utf-8"))
    ast.parse(ENGINE.read_text(encoding="utf-8"))

    # Verify integration hooks.
    assert "TM_INPUT_PIPELINE_V1" in ENGINE.read_text(encoding="utf-8")
    assert "input_start" in MASTER.read_text(encoding="utf-8")
    assert "Generate Video From This Project" in MODULE.read_text(encoding="utf-8")

except Exception as exc:
    for f, content in originals.items():
        f.write_bytes(content)
    raise SystemExit(
        "INSTALL FAILED — all original files restored.\n"
        f"Reason: {exc}\nBackup: {backup}"
    )

print("\nADVANCED INPUT PIPELINE INTEGRATION SUCCESS")
print("Dashboard:", MASTER)
print("Input module:", MODULE)
print("Video engine:", ENGINE)
print("Backup:", backup)
print("Python compile + AST validation: PASSED")
print("\nRestart Dashboard before testing.")
print("Uploaded project images and TXT/MD context are now wired into the engine.")
print("PDF extraction, audio transcription and renderer settings remain pending.")
