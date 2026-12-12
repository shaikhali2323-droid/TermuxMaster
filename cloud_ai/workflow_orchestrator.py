import argparse
import json
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
TASKS_DIR = BASE / "tasks"
PLANNER = BASE / "task_planner.py"
APPROVAL_GATE = BASE / "approval_gate.py"
STATUS_UPDATER = BASE / "task_status.py"


def run_workflow(task, project=None):
    if not task.strip():
        print("ERROR: Task cannot be empty.")
        return 4

    TASKS_DIR.mkdir(parents=True, exist_ok=True)
    before = {p.name for p in TASKS_DIR.glob("task_*.json")}

    command = [sys.executable, str(PLANNER), task]
    if project:
        command.extend(["--project", project])

    print("\n===== WORKFLOW: TASK PLANNING =====")
    result = subprocess.run(command, cwd=BASE.parent, check=False)

    if result.returncode == 5:
        print("\nWORKFLOW STOPPED: Task was already completed.")
        print("Previous result is available in memory.")
        return 5

    if result.returncode != 0:
        print("ERROR: Planner failed.")
        return 4

    after = {p.name for p in TASKS_DIR.glob("task_*.json")}
    created = sorted(after - before)

    if len(created) == 1:
        task_path = TASKS_DIR / created[0]
    else:
        print("Checking for one existing eligible task...")
        eligible = []

        for path in TASKS_DIR.glob("task_*.json"):
            try:
                item = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue

            skills = item.get("matched_skills", []) if isinstance(item, dict) else []
            allowed_skill = isinstance(skills, list) and any(
                isinstance(skill, dict)
                and skill.get("name") == "video_status_checker"
                for skill in skills
            )

            if (
                isinstance(item, dict)
                and item.get("task", "").strip().casefold() == task.strip().casefold()
                and item.get("project") == project
                and item.get("status") == "planned"
                and item.get("execution_enabled") is False
                and allowed_skill
            ):
                eligible.append(path)

        if len(eligible) != 1:
            print("STOP: Expected exactly one eligible existing task.")
            print("Eligible tasks found:", len(eligible))
            return 4

        task_path = eligible[0]
        print("Reusing eligible task:", task_path.name)

    try:
        data = json.loads(task_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print("ERROR: Cannot read planned task:", error)
        return 4

    if not isinstance(data, dict):
        print("ERROR: Invalid task structure.")
        return 4

    print("\n===== WORKFLOW VALIDATION =====")
    print("Task file:", task_path.name)
    print("Project:", data.get("project") or "General")
    print("Status:", data.get("status"))
    print("Execution enabled:", data.get("execution_enabled"))

    for skill in data.get("matched_skills", []):
        if isinstance(skill, dict):
            print("Matched skill:", skill.get("name"))

    if data.get("status") != "planned":
        print("STOP: Task is not planned.")
        return 4

    print("\n===== WORKFLOW: APPROVAL GATE =====")
    print("Review the plan and approve only if correct.")

    approval = subprocess.run(
        [sys.executable, str(APPROVAL_GATE), str(task_path)],
        cwd=BASE.parent,
        check=False
    )

    print("Approval result code:", approval.returncode)

    # APPROVAL_GATE_REVIEW_ONLY_V2
    if approval.returncode == 10:
        print("\\nPLAN REVIEW ACKNOWLEDGED.")
        print("No execution was performed.")
        print("Task remains planned; it is NOT completed.")
        return 10

    if approval.returncode != 0:
        print("Task NOT completed. Manual review required.")
        return approval.returncode

    print("\n===== WORKFLOW: UPDATE TASK STATUS =====")
    update = subprocess.run(
        [sys.executable, str(STATUS_UPDATER), task_path.name, "completed"],
        cwd=BASE.parent,
        check=False
    )

    if update.returncode != 0:
        print("ERROR: Automatic status update failed.")
        return 4

    print("\nWORKFLOW SUCCESS: Task marked completed.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("task", help="Task description")
    parser.add_argument("--project", default=None)
    args = parser.parse_args()

    sys.exit(run_workflow(args.task, args.project))
