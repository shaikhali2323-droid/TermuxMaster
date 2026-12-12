import json
import subprocess
import sys
from pathlib import Path
from datetime import datetime

ROOT = Path.home() / "TermuxMaster"
AI = ROOT / "cloud_ai"
TASKS = AI / "tasks"
PLANNER = AI / "task_planner.py"

TASK = "Check sample_video video status"
PROJECT = "TermuxMaster"

def fail(msg):
    print("\n[FAIL]", msg)
    sys.exit(1)

if not PLANNER.exists() or not TASKS.is_dir():
    fail("Planner or tasks directory missing.")

before = {p.name for p in TASKS.glob("task_*.json")}

print("Starting safe planning test...")
result = subprocess.run(
    [sys.executable, str(PLANNER), TASK, "--project", PROJECT],
    input="1\n",
    text=True,
    capture_output=True,
    cwd=ROOT,
    timeout=120
)

print(result.stdout)
if result.stderr:
    print("STDERR:", result.stderr)

after = [p for p in TASKS.glob("task_*.json")
         if p.name not in before]

if not after:
    fail("No new task created. Check duplicate detection or planner output.")

created = max(after, key=lambda p: p.stat().st_mtime)

try:
    data = json.loads(created.read_text())
except Exception as e:
    fail(f"Could not read task JSON: {e}")

print("\n===== TASK VALIDATION =====")
print("File:", created.name)

def find_value(obj, names):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in names:
                return v
        for v in obj.values():
            found = find_value(v, names)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = find_value(v, names)
            if found is not None:
                return found
    return None

skills = find_value(data, {"matched_skills"})
status = find_value(data, {"status"})
execution = find_value(data, {"execution_enabled"})
project = find_value(data, {"project"})
description = find_value(data, {"task", "description", "task_description"})

print("Description:", description)
print("Project:", project)
print("Matched skills:", skills)
print("Status:", status)
print("Execution enabled:", execution)

checks = {
    "Correct skill": isinstance(skills, list) and
                     "video_status_checker" in skills,
    "Planned status": status == "planned",
    "Execution disabled": execution is False,
    "Correct project": project == PROJECT,
}

for name, passed in checks.items():
    print(f"{name}: {'PASS' if passed else 'FAIL'}")

if all(checks.values()):
    print("\nSMART PLANNING END-TO-END TEST: PASS")
else:
    print("\nVALIDATION FAILED. Task was NOT executed.")
    sys.exit(2)

print("Execution: DISABLED")
