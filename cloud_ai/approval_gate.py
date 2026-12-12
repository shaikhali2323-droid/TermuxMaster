import json
import re
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
TASKS_DIR = BASE / "tasks"
EXECUTOR = BASE / "readonly_executor.py"

PATTERN = re.compile(
    r"check\s+([a-zA-Z0-9_-]+)\s+video\s+status",
    re.IGNORECASE
)

def main():
    if len(sys.argv) != 2:
        print("Usage: python cloud_ai/approval_gate.py TASK_JSON")
        return 4

    task_path = Path(sys.argv[1]).resolve()

    if task_path.parent != TASKS_DIR.resolve() or not task_path.is_file():
        print("BLOCKED: Invalid task file.")
        return 4

    try:
        with task_path.open(encoding="utf-8") as f:
            task = json.load(f)
    except (OSError, json.JSONDecodeError) as error:
        print("ERROR:", error)
        return 4

    if not isinstance(task, dict):
        print("BLOCKED: Invalid task.")
        return 4

    print("\n===== CLOUD AI APPROVAL GATE =====")
    print("Task:", task.get("task"))
    print("Project:", task.get("project"))
    print("Status:", task.get("status"))
    print("Execution enabled:", task.get("execution_enabled"))

    print("\n===== PROPOSED PLAN =====")
    for number, step in enumerate(task.get("steps", []), 1):
        print(f"{number}. {step}")

    skills = task.get("matched_skills", [])
    valid_skill = (
        isinstance(skills, list)
        and any(
            isinstance(item, dict)
            and item.get("name") == "video_status_checker"
            for item in skills
        )
    )

    command = task.get("task", "")
    supported = (
        task.get("project") == "TermuxMaster"
        and task.get("status") == "planned"
        and task.get("execution_enabled") is False
        and valid_skill
        and isinstance(command, str)
        and PATTERN.fullmatch(command.strip()) is not None
    )

    if not supported:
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
            print("\\nBLOCKED: Task is not eligible for plan review.")
            return 4

        print("\\n===== REVIEW-ONLY PLAN APPROVAL =====")
        print("This task is NOT executable by the current executor.")
        print("No command, script, or skill will be run.")
        answer = input("Type REVIEW to acknowledge this plan: ").strip()

        if answer != "REVIEW":
            print("Review acknowledgement not given.")
            print("No task executed or modified.")
            return 4

        print("\\nPLAN REVIEW ACKNOWLEDGED.")
        print("Execution: NOT PERFORMED")
        print("Task status: REMAINS PLANNED")
        return 10

    if not EXECUTOR.is_file():
        print("ERROR: Executor not found.")
        return 3

    print("\nOnly a read-only video status check is allowed.")
    answer = input("Type APPROVE to continue: ").strip()

    if answer != "APPROVE":
        print("Approval not given. No task executed.")
        return 4

    print("\nApproval received. Starting read-only check...\n")

    result = subprocess.run(
        [sys.executable, str(EXECUTOR), str(task_path), "--approved"],
        cwd=BASE.parent,
        check=False
    )

    print("Approval Gate return code:", result.returncode)
    sys.exit(result.returncode)

if __name__ == "__main__":
    sys.exit(main())
