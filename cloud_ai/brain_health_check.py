import ast
import json
import py_compile
from pathlib import Path
from collections import Counter

BASE = Path(__file__).resolve().parent
TASKS = BASE / "tasks"
MEMORY = BASE / "memory" / "history.jsonl"
DASHBOARD = BASE / "dashboard.py"

passed = []
warnings = []
errors = []

def check(ok, success, failure, warning=False):
    if ok:
        passed.append(success)
    elif warning:
        warnings.append(failure)
    else:
        errors.append(failure)

print("\n" + "=" * 48)
print("       CLOUD AI BRAIN HEALTH SCANNER")
print("=" * 48)

# 1. Python module syntax
modules = sorted(BASE.glob("*.py"))
for file in modules:
    try:
        source = file.read_text(encoding="utf-8")
        ast.parse(source)
        py_compile.compile(str(file), doraise=True)
        passed.append(f"Python module OK: {file.name}")
    except Exception as exc:
        errors.append(f"Python module ERROR: {file.name}: {exc}")

print(f"\n[1] Python Modules: {len(modules)}")

# 2. Task JSON integrity
task_files = sorted(TASKS.glob("task_*.json")) if TASKS.exists() else []
tasks = {}
for file in task_files:
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        tasks[file.name] = data
        passed.append(f"Task JSON OK: {file.name}")
    except Exception as exc:
        errors.append(f"Task JSON ERROR: {file.name}: {exc}")

print(f"[2] Task files: {len(task_files)}")

# 3. Memory integrity
records = []
malformed = 0

if MEMORY.exists():
    for line_no, line in enumerate(
        MEMORY.read_text(encoding="utf-8").splitlines(), 1
    ):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except Exception:
            malformed += 1
            errors.append(f"Malformed memory line: {line_no}")
else:
    warnings.append("Memory history file not found.")

ids = [
    r.get("task_id") for r in records
    if r.get("task_id")
]
duplicates = [
    key for key, count in Counter(ids).items()
    if count > 1
]

check(
    malformed == 0,
    "Memory JSONL is valid",
    f"Malformed memory records: {malformed}"
)
check(
    not duplicates,
    "No duplicate memory Task IDs",
    f"Duplicate memory Task IDs: {duplicates}",
    warning=True
)

print(f"[3] Memory records: {len(records)}")

# 4. Task-memory matching
task_names = set(tasks)
missing_tasks = []
status_mismatches = []

for record in records:
    task_id = record.get("task_id")
    if not task_id:
        continue

    if task_id not in task_names:
        missing_tasks.append(task_id)
        continue

    task_status = tasks[task_id].get("status")
    memory_status = record.get("status")

    if task_status and memory_status and task_status != memory_status:
        status_mismatches.append(
            (task_id, task_status, memory_status)
        )

check(
    not missing_tasks,
    "All memory task references exist",
    f"Missing task files: {missing_tasks}"
)
check(
    not status_mismatches,
    "Task and memory statuses match",
    f"Status mismatches: {status_mismatches}",
    warning=True
)

print(f"[4] Task-memory matching checked")

# 5. Quarantine verification
quarantined = [
    name for name, data in tasks.items()
    if data.get("status") == "quarantined"
]

quarantine_memory = [
    r for r in records if r.get("status") == "quarantined"
]

print(f"[5] Quarantined task files: {len(quarantined)}")
print(f"    Quarantined memory records: {len(quarantine_memory)}")

# 6. Dashboard checks (label-based verification)
if DASHBOARD.exists():
    dashboard_text = DASHBOARD.read_text(encoding="utf-8")
    for label in (
        "Quarantine Suspicious Task",
        "View Quarantined Tasks"
    ):
        check(
            label.lower() in dashboard_text.lower(),
            f"Dashboard feature found: {label}",
            f"Dashboard feature missing: {label}",
            warning=True
        )
else:
    warnings.append("Dashboard file not found.")

# 7. Executor and approval modules presence
names = {p.name for p in modules}
for candidates, label in [
    ({"readonly_executor.py"}, "Read-only executor"),
    ({"approval_gate.py", "approval.py"}, "Approval module"),
    ({"memory.py"}, "Memory module"),
]:
    check(
        bool(names.intersection(candidates)),
        f"{label} module found",
        f"{label} module not found",
        warning=True
    )

# 8. Final report
print("\n" + "=" * 48)
print("              FINAL AUDIT REPORT")
print("=" * 48)

print(f"PASS     : {len(passed)}")
print(f"WARNINGS : {len(warnings)}")
print(f"ERRORS   : {len(errors)}")

if warnings:
    print("\n--- WARNINGS ---")
    for item in warnings:
        print("! " + item)

if errors:
    print("\n--- ERRORS ---")
    for item in errors:
        print("X " + item)

print("\n--- SYSTEM STATUS ---")
if errors:
    print("NEEDS REPAIR: Critical integrity errors found.")
elif warnings:
    print("PARTIAL HEALTH: Review warnings.")
else:
    print("HEALTHY: All checks passed.")

print("\nREAD-ONLY AUDIT: No task or memory data modified.")
print("=" * 48)
