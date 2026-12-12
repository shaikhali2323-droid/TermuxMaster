#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail

ROOT="$HOME/TermuxMaster"
PROJECT="Childern_story_in_marathi"
BACKUP="$ROOT/backups/scene_planner_$(date +%Y%m%d_%H%M%S)"

mkdir -p "$ROOT/scripts" "$ROOT/backups" "$ROOT/output"
[ -d "$ROOT/input_projects/$PROJECT" ] || {
  echo "ERROR: Project folder not found: $ROOT/input_projects/$PROJECT"
  exit 1
}

mkdir -p "$BACKUP"
[ ! -f "$ROOT/scene_planner.py" ] || cp "$ROOT/scene_planner.py" "$BACKUP/"
echo "Backup: $BACKUP"

cat > "$ROOT/scene_planner.py" <<'PY'
#!/usr/bin/env python3
import json, sys, re, shutil
from pathlib import Path
from datetime import datetime

HOME = Path.home()
ROOT = HOME / "TermuxMaster"
PROJECTS = ROOT / "input_projects"
ASSETS = HOME / "AI_VIDEO_SYSTEM" / "assets" / "project_inputs"
OUT = ROOT / "output"

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXT = {".mp4", ".mov", ".mkv"}

def read_manifest(folder):
    p = folder / "manifest.json"
    if not p.exists():
        return {}, p
    try:
        return json.loads(p.read_text(encoding="utf-8")), p
    except Exception as e:
        print("Manifest warning:", e)
        return {}, p

def find_topic(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in ("topic", "title", "subject", "story", "description"):
                if isinstance(v, str) and v.strip():
                    return v.strip()
        for v in obj.values():
            found = find_topic(v)
            if found:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = find_topic(v)
            if found:
                return found
    return ""

def collect_images(project, manifest):
    candidates = []
    for base in (project, ASSETS / project.name):
        if base.exists():
            candidates.extend(p for p in base.rglob("*")
                              if p.is_file() and p.suffix.lower() in IMAGE_EXT)
    # Include manifest-referenced image paths where they exist.
    def walk(obj):
        if isinstance(obj, dict):
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)
        elif isinstance(obj, str):
            p = Path(obj).expanduser()
            options = [p, project / p, ASSETS / project.name / p.name]
            for q in options:
                if q.is_file() and q.suffix.lower() in IMAGE_EXT:
                    candidates.append(q)
    walk(manifest)
    unique = {}
    for p in candidates:
        try:
            unique[str(p.resolve())] = p.resolve()
        except Exception:
            pass
    return sorted(unique.values())

def image_info(path):
    info = {"path": str(path), "name": path.name, "readable": True}
    try:
        from PIL import Image
        with Image.open(path) as im:
            info.update(width=im.width, height=im.height, format=im.format)
            im.verify()
    except ImportError:
        info["note"] = "Pillow not installed; file existence checked only"
    except Exception as e:
        info["readable"] = False
        info["error"] = str(e)
    return info

def safe_name(s):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", s).strip("_") or "project"

def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "Childern_story_in_marathi"
    project = PROJECTS / name
    if not project.is_dir():
        raise SystemExit(f"Project not found: {project}")

    manifest, manifest_path = read_manifest(project)
    topic = find_topic(manifest) or name.replace("_", " ")
    images = collect_images(project, manifest)
    if not images:
        raise SystemExit("No image files found. Scene plan was not created.")

    image_data = [image_info(p) for p in images]
    usable = [x for x in image_data if x["readable"]]
    if not usable:
        raise SystemExit("No readable images found.")

    # A transparent planning template: it does not claim to identify image contents.
    scene_specs = [
        ("प्रस्तावना", "कथेची सुरुवात आणि विषयाची ओळख."),
        ("ओळख", "मुख्य विषयाची ओळख करून देणारा भाग."),
        ("मुख्य प्रसंग", "कथेतील मुख्य कल्पना किंवा घटना."),
        ("शिकण्याचा भाग", "कथेतून मिळणारा संदेश किंवा माहिती."),
        ("समारोप", "कथेचा शेवट आणि लक्षात ठेवण्यासारखा संदेश.")
    ]

    scenes = []
    for i, (label, purpose) in enumerate(scene_specs):
        img = usable[i % len(usable)]
        narration = f"{topic}. {purpose}"
        scenes.append({
            "scene": i + 1,
            "title": label,
            "purpose": purpose,
            "image": img["path"],
            "image_name": img["name"],
            "narration_mr": narration,
            "caption_mr": narration,
            "duration_seconds": 7,
            "visual_analysis": "Not performed: no vision-AI provider configured."
        })

    output = OUT / name
    output.mkdir(parents=True, exist_ok=True)
    plan = {
        "project": name,
        "topic": topic,
        "created_at": datetime.now().astimezone().isoformat(),
        "planner_version": "1.0",
        "status": "PLAN_CREATED",
        "image_count": len(usable),
        "scene_count": len(scenes),
        "limitations": [
            "Scene titles and narration are topic-based templates.",
            "Image contents and characters were not semantically recognized.",
            "Scenes reuse available images in order when fewer images than scenes exist.",
            "This plan is exported separately; existing video pipeline is not modified."
        ],
        "images": image_data,
        "scenes": scenes
    }

    json_path = output / "scene_plan.json"
    md_path = output / "scene_plan.md"

    if json_path.exists():
        shutil.copy2(json_path, json_path.with_suffix(".json.previous"))
    if md_path.exists():
        shutil.copy2(md_path, md_path.with_suffix(".md.previous"))

    json_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        f"# Scene Plan: {name}", "",
        f"**Topic:** {topic}",
        f"**Images:** {len(usable)} | **Scenes:** {len(scenes)}", "",
        "> Template-based plan. Image-content recognition is not enabled.", ""
    ]
    for s in scenes:
        lines += [
            f"## Scene {s['scene']}: {s['title']}",
            f"- Image: `{s['image_name']}`",
            f"- Duration: {s['duration_seconds']} seconds",
            f"- Purpose: {s['purpose']}",
            f"- Marathi narration: {s['narration_mr']}",
            f"- Caption: {s['caption_mr']}", ""
        ]
    md_path.write_text("\n".join(lines), encoding="utf-8")

    print("\n===== SCENE PLANNER RESULT =====")
    print("Project:", name)
    print("Topic:", topic)
    print("Readable images:", len(usable))
    print("Scenes created:", len(scenes))
    print("JSON:", json_path)
    print("Markdown:", md_path)
    print("\nNOTE: Existing video pipeline was not changed.")

if __name__ == "__main__":
    main()
PY

python -m py_compile "$ROOT/scene_planner.py"
python "$ROOT/scene_planner.py" "$PROJECT"

echo
echo "INSTALL + VALIDATION COMPLETE"
