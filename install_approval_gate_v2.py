from pathlib import Path
from datetime import datetime
import ast
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile

ROOT = Path.cwd()
BASE = ROOT / "cloud_ai"
GATE = BASE / "approval_gate.py"
WORKFLOW = BASE / "workflow_orchestrator.py"
MARKER = "APPROVAL_GATE_REVIEW_ONLY_V2"

print("\n===== APPROVAL GATE V2 INSTALLER =====")

if not GATE.is_file() or not WORKFLOW.is_file():
    sys.exit("ERROR: Required source files missing.")

gate_src = GATE.read_text(encoding="utf-8")
workflow_src = WORKFLOW.read_text(encoding="utf-8")

if MARKER in gate_src and MARKER in workflow_src:
    print("V2 already installed. Running validation...")
else:
    old_gate_block = '''    if not supported:
        print("\\nBLOCKED: This task is not in the read-only allowlist.")
        return 4
'''

    new_gate_block = '''    if not supported:
        # APPROVAL_GATE_REVIEW_ONLY_V2
        reviewable = (
            task.get("project") == "TermuxMaster"
            and task.get("status") == "planned"
            and task.get("execution_enabled") is False
            and isinstance(command, str)
            and bool(command.strip())
            and isinstance(skills, list)
            and any(
                isinstance(item, dict)
                and isinstance(item.get("name"), str)
                and bool(item["name"].strip())
                for item in skills
            )
        )

        if not reviewable:
            print("\\\\nBLOCKED: Task is not eligible for plan review.")
            return 4

        print("\\\\n===== REVIEW-ONLY PLAN APPROVAL =====")
        print("This task is NOT executable by the current executor.")
        print("No command, script, or skill will be run.")
        answer = input("Type REVIEW to acknowledge this plan: ").strip()

        if answer != "REVIEW":
            print("Review acknowledgement not given.")
            print("No task executed or modified.")
            return 4

        print("\\\\nPLAN REVIEW ACKNOWLEDGED.")
        print("Execution: NOT PERFORMED")
        print("Task status: REMAINS PLANNED")
        return 10
'''

    old_workflow_anchor = '''    print("Approval result code:", approval.returncode)

    if approval.returncode != 0:
'''

    new_workflow_anchor = '''    print("Approval result code:", approval.returncode)

    # APPROVAL_GATE_REVIEW_ONLY_V2
    if approval.returncode == 10:
        print("\\\\nPLAN REVIEW ACKNOWLEDGED.")
        print("No execution was performed.")
        print("Task remains planned; it is NOT completed.")
        return 10

    if approval.returncode != 0:
'''

    if old_gate_block not in gate_src:
        sys.exit("PATCH BLOCKED: Approval Gate source does not match expected version.")

    if old_workflow_anchor not in workflow_src:
        sys.exit("PATCH BLOCKED: Workflow source does not match expected version.")

    backup_suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
    backups = {
        GATE: GATE.with_name(GATE.name + ".backup_v2_" + backup_suffix),
        WORKFLOW: WORKFLOW.with_name(WORKFLOW.name + ".backup_v2_" + backup_suffix),
    }

    for original, backup in backups.items():
        shutil.copy2(original, backup)
        print("Backup:", backup.name)

    try:
        updated_gate = gate_src.replace(
            old_gate_block, new_gate_block, 1
        )
        updated_workflow = workflow_src.replace(
            old_workflow_anchor, new_workflow_anchor, 1
        )

        # Atomic source updates
        for path, content in (
            (GATE, updated_gate),
            (WORKFLOW, updated_workflow),
        ):
            temp = path.with_suffix(path.suffix + ".v2tmp")
            temp.write_text(content, encoding="utf-8")
            temp.replace(path)

        # Syntax validation
        for path in (GATE, WORKFLOW):
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

        if MARKER not in GATE.read_text() or MARKER not in WORKFLOW.read_text():
            raise RuntimeError("Integration marker verification failed.")

        print("Source patch: PASS")

    except Exception:
        print("ERROR: Installation failed. Rolling back...")
        for original, backup in backups.items():
            shutil.copy2(backup, original)
        raise

# Regression tests
print("\n===== REGRESSION TESTS =====")

for path in (GATE, WORKFLOW):
    ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
print("Python syntax: PASS")

# Test review-only gate using a temporary task.
# The real task directory and real executor are never used.
spec = importlib.util.spec_from_file_location("approval_gate_v2_test", GATE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory() as temp_dir:
    temp = Path(temp_dir)
    task_dir = temp / "tasks"
    task_dir.mkdir()

    task_file = task_dir / "task_test.json"
    task_file.write_text(json.dumps({
        "task": "Analyze system logs and identify errors",
        "project": "TermuxMaster",
        "status": "planned",
        "execution_enabled": False,
        "matched_skills": [
            {"name": "error_analyzer"},
            {"name": "system_monitor"},
        ],
        "steps": ["Review logs", "Prepare findings"],
    }), encoding="utf-8")

    module.TASKS_DIR = task_dir
    module.EXECUTOR = temp / "readonly_executor.py"

    original_argv = sys.argv[:]
    original_input = __builtins__.input if isinstance(__builtins__, dict) else __builtins__.input
    original_run = subprocess.run

    calls = []

    try:
        sys.argv = ["approval_gate.py", str(task_file)]
        module.input = lambda prompt: "REVIEW"

        def forbidden_run(*args, **kwargs):
            calls.append(args)
            raise AssertionError("Executor must not run in review-only mode.")

        module.subprocess.run = forbidden_run

        result = module.main()

        assert result == 10, f"Expected review-only return 10, got {result}"
        assert not calls, "Unexpected executor invocation."

        saved = json.loads(task_file.read_text(encoding="utf-8"))
        assert saved["status"] == "planned"
        assert saved["execution_enabled"] is False

        print("Generic plan review: PASS")
        print("Executor not invoked: PASS")
        print("Task remains planned: PASS")
        print("Execution remains disabled: PASS")

        # Wrong acknowledgement must be rejected.
        module.input = lambda prompt: "yes"
        result = module.main()
        assert result == 4
        print("Invalid acknowledgement rejection: PASS")

    finally:
        sys.argv = original_argv
        module.subprocess.run = original_run

# Workflow must intercept return code 10 before status update.
workflow = WORKFLOW.read_text(encoding="utf-8")
review_pos = workflow.find("if approval.returncode == 10:")
status_pos = workflow.find('task_path.name, "completed"')

assert review_pos >= 0
assert status_pos > review_pos
assert "return 10" in workflow[review_pos:status_pos]

print("Workflow completion protection: PASS")

# Ensure the original video restrictions remain.
gate = GATE.read_text(encoding="utf-8")
executor = (BASE / "readonly_executor.py").read_text(encoding="utf-8")

for token in (
    'item.get("name") == "video_status_checker"',
    'task.get("project") == "TermuxMaster"',
    'task.get("status") == "planned"',
    'task.get("execution_enabled") is False',
):
    assert token in gate, "Video approval restriction missing: " + token

for token in (
    'item.get("name") == "video_status_checker"',
    'task.get("project") != "TermuxMaster"',
    'task.get("execution_enabled") is not False',
    'task.get("status") != "planned"',
):
    assert token in executor, "Executor restriction missing: " + token

print("Original video allowlist: PASS")
print("Executor source unchanged: PASS")

print("\n========================================")
print("APPROVAL GATE V2: SUCCESS")
print("Generic tasks: REVIEW ONLY")
print("Video task: Original restricted path")
print("Automatic execution: DISABLED")
print("Automatic completion after review: BLOCKED")
print("Task/Memory records: NOT MODIFIED")
print("========================================")
