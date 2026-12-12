from pathlib import Path
import ast
import json
import re
import sys

ROOT = Path.cwd()
CLOUD = ROOT / "cloud_ai"
TASK_ID = "task_20261212_173633_348025.json"

print("\n========================================")
print("     APPROVAL GATE INTEGRATION AUDIT")
print("========================================")

if not CLOUD.is_dir():
    print("ERROR: cloud_ai directory not found.")
    sys.exit(1)

# 1. Discover relevant Python files
all_py = sorted(CLOUD.rglob("*.py"))
terms = (
    "approval", "approve", "executor", "orchestrat",
    "execution", "quarantine", "dashboard"
)

candidates = []
for file in all_py:
    name = file.name.lower()
    try:
        source = file.read_text(errors="replace")
    except OSError:
        continue
    if any(term in name for term in terms) or any(
        re.search(r"\b" + re.escape(term) + r"\b", source, re.I)
        for term in terms
    ):
        candidates.append((file, source))

print(f"\n[1] Python files discovered: {len(all_py)}")
print(f"[2] Approval/execution candidates: {len(candidates)}")

for file, _ in candidates:
    print(" -", file.relative_to(ROOT))

# 2. Syntax validation
syntax_ok = 0
syntax_fail = []
for file in all_py:
    try:
        ast.parse(file.read_text(errors="replace"), filename=str(file))
        syntax_ok += 1
    except Exception as exc:
        syntax_fail.append((file, str(exc)))

print(f"\n[3] Python syntax: {syntax_ok}/{len(all_py)} PASS")
for file, error in syntax_fail:
    print("SYNTAX ERROR:", file.relative_to(ROOT), error)

# 3. Dashboard approval menu references
dashboard = CLOUD / "dashboard.py"
if dashboard.exists():
    src = dashboard.read_text(errors="replace")
    print("\n[4] DASHBOARD APPROVAL REFERENCES")
    lines = src.splitlines()
    hits = [
        i for i, line in enumerate(lines)
        if re.search(r"approval|approve|quarantine|execution", line, re.I)
    ]
    if hits:
        shown = set()
        for i in hits[:20]:
            for j in range(max(0, i-2), min(len(lines), i+3)):
                if j not in shown:
                    print(f"{j+1:4}: {lines[j]}")
                    shown.add(j)
    else:
        print("No matching references found.")
else:
    print("\n[4] dashboard.py NOT FOUND")

# 4. Approval and execution logic references
patterns = {
    "approval status": r"\bapproved\b|\bapproval\b",
    "planned status": r"\bplanned\b",
    "quarantine status": r"\bquarantined?\b",
    "execution flag": r"execution_enabled",
    "user confirmation": r"input\s*\(",
    "project restriction": r"TermuxMaster",
    "skill restriction": r"video_status_checker",
    "task validation": r"task\.get|data\.get|status",
}

print("\n[5] SAFETY LOGIC DISCOVERY")
for label, pattern in patterns.items():
    found = []
    for file, source in candidates:
        for number, line in enumerate(source.splitlines(), 1):
            if re.search(pattern, line, re.I):
                found.append((file, number, line.strip()))
    print(f"\n{label}: {len(found)} reference(s)")
    for file, number, line in found[:5]:
        print(f"  {file.name}:{number}: {line[:180]}")

# 5. Inspect the newly created task (read-only)
task_file = CLOUD / "tasks" / TASK_ID
print("\n[6] NEW TASK READ-ONLY CHECK")
if task_file.exists():
    try:
        task = json.loads(task_file.read_text())
        skills = task.get("matched_skills", [])
        names = [
            s.get("name") for s in skills if isinstance(s, dict)
        ]
        checks = {
            "Project is TermuxMaster":
                task.get("project") == "TermuxMaster",
            "Status is planned":
                task.get("status") == "planned",
            "error_analyzer selected":
                "error_analyzer" in names,
            "Execution disabled":
                task.get("execution_enabled") is False,
        }
        for label, passed in checks.items():
            print(f"{label}: {'PASS' if passed else 'FAIL'}")
        print("Task ID:", task_file.stem)
        print("Skills:", names)
    except Exception as exc:
        print("TASK JSON ERROR:", exc)
else:
    print("Task file not found:", task_file)

# 6. Print relevant source sections for precise next-step patching
print("\n[7] APPROVAL/EXECUTOR SOURCE EXCERPTS")
for file, source in candidates:
    if not any(x in file.name.lower() for x in
               ("approval", "executor", "orchestrat")):
        continue
    print(f"\n--- {file.relative_to(ROOT)} ---")
    lines = source.splitlines()
    hits = [
        i for i, line in enumerate(lines)
        if re.search(
            r"def |class |approved|approval|execution_enabled|"
            r"quarantin|video_status_checker|TermuxMaster",
            line, re.I
        )
    ]
    shown = set()
    for i in hits[:35]:
        for j in range(max(0, i-1), min(len(lines), i+2)):
            if j not in shown:
                print(f"{j+1:4}: {lines[j][:200]}")
                shown.add(j)

print("\n========================================")
print("AUDIT COMPLETE")
print("Files modified: NONE")
print("Task/Memory modified: NONE")
print("Execution performed: NO")
print("========================================")
print("Share the complete output for the verified")
print("Approval Gate integration patch.")
