import json
import subprocess
import sys
from memory import search_task
from pathlib import Path

BASE = Path(__file__).resolve().parent
PROJECTS_FILE = BASE / "config" / "projects.json"
SKILLS_FILE = BASE / "skills.json"
TASKS_DIR = BASE / "tasks"
PLANNER = BASE / "task_planner.py"
APPROVAL_GATE = BASE / "approval_gate.py"
STATUS_MANAGER = BASE / "task_status.py"
WORKFLOW = BASE / "workflow_orchestrator.py"


def load_json(path):
    try:
        with path.open(encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as error:
        print("ERROR:", error)
        return None


def show_projects():
    print("\n===== CLOUD AI PROJECTS =====")
    projects = load_json(PROJECTS_FILE)

    if not isinstance(projects, list):
        print("Project list unavailable.")
        return

    for i, project in enumerate(projects, 1):
        if not isinstance(project, dict):
            continue
        status = "FOUND" if project.get("exists") else "MISSING"
        print(f"{i}. {project.get('name', 'Unknown'):20} [{status}]")
        print("   ", project.get("path", ""))

    print("\nTotal Projects:", len(projects))


def show_skills():
    print("\n===== CLOUD AI SKILLS =====")
    skills = load_json(SKILLS_FILE)

    if not isinstance(skills, dict):
        print("Skills list unavailable.")
        return

    for i, (name, info) in enumerate(skills.items(), 1):
        print(f"\n{i}. {name}")
        print("   Description:", info.get("description", ""))
        print("   Projects:", ", ".join(info.get("projects", [])))


def create_task_plan():
    print("\n===== CREATE TASK PLAN =====")
    projects = load_json(PROJECTS_FILE)

    if not isinstance(projects, list):
        return

    available = [
        p for p in projects
        if isinstance(p, dict) and p.get("exists")
    ]

    print("Available Projects:")
    for i, project in enumerate(available, 1):
        print(f"{i}. {project['name']}")

    print("0. General task (no project)")
    choice = input("\nSelect project number: ").strip()

    if choice == "0":
        project = None
    elif choice.isdigit() and 1 <= int(choice) <= len(available):
        project = available[int(choice) - 1]["name"]
    else:
        print("Invalid project selection.")
        return

    task = input("Enter task description: ").strip()

    if not task:
        print("Task cannot be empty.")
        return

    command = [sys.executable, str(PLANNER), task]

    if project:
        command.extend(["--project", project])

    print("\nCreating task plan...\n")
    subprocess.run(command, cwd=BASE.parent, check=False)


def get_tasks_by_status(status):
    TASKS_DIR.mkdir(exist_ok=True)
    results = []

    for path in sorted(TASKS_DIR.glob("task_*.json")):
        try:
            data = load_json(path)
            if isinstance(data, dict) and data.get("status") == status:
                results.append((path, data))
        except (OSError, json.JSONDecodeError):
            continue

    return results


def get_pending_tasks():
    return get_tasks_by_status("planned")


def show_task_list(status, heading):
    print(f"\n===== {heading} =====")
    tasks = get_tasks_by_status(status)

    if not tasks:
        print("No tasks found.")
        return

    for i, (path, task) in enumerate(tasks, 1):
        print(f"\n{i}. {task.get('task', 'Unknown task')}")
        print("   Project:", task.get("project") or "General")
        print("   Status:", task.get("status", "unknown").upper())
        print("   File:", path.name)

    print(f"\nTotal {heading}:", len(tasks))


def show_pending_tasks():
    show_task_list("planned", "PENDING TASKS")


def show_completed_tasks():
    show_task_list("completed", "COMPLETED TASKS")


def start_approval_gate():
    print("\n===== APPROVAL GATE =====")
    pending = get_pending_tasks()

    if not pending:
        print("No pending tasks available.")
        return

    for i, (path, task) in enumerate(pending, 1):
        print(f"{i}. {task.get('task', 'Unknown task')}")
        print("   Project:", task.get("project") or "General")

    choice = input("\nSelect task number: ").strip()

    if not choice.isdigit():
        print("Invalid selection.")
        return

    index = int(choice) - 1

    if index < 0 or index >= len(pending):
        print("Invalid selection.")
        return

    task_path = pending[index][0]

    print("\nStarting Approval Gate...")
    print("The gate will show the plan and ask for exact approval.")
    subprocess.run(
        [sys.executable, str(APPROVAL_GATE), str(task_path)],
        cwd=BASE.parent,
        check=False
    )


def update_task_status():
    print("\n===== UPDATE TASK STATUS =====")
    pending = get_pending_tasks()

    if not pending:
        print("No planned tasks available.")
        return

    for i, (path, task) in enumerate(pending, 1):
        print(f"{i}. {task.get('task', 'Unknown task')}")
        print("   Project:", task.get("project") or "General")
        print("   File:", path.name)

    choice = input("\nSelect task number: ").strip()

    if not choice.isdigit():
        print("Invalid selection.")
        return

    index = int(choice) - 1

    if index < 0 or index >= len(pending):
        print("Invalid selection.")
        return

    task_path = pending[index][0]

    print("\nSelect new status:")
    print("1. Completed")
    print("2. Failed")
    print("3. Cancelled")

    status_choice = input("Select status: ").strip()
    statuses = {
        "1": "completed",
        "2": "failed",
        "3": "cancelled"
    }

    new_status = statuses.get(status_choice)

    if not new_status:
        print("Invalid status selection.")
        return

    confirm = input(
        f"Confirm update to {new_status.upper()}? (yes/no): "
    ).strip().casefold()

    if confirm != "yes":
        print("Status update cancelled.")
        return

    subprocess.run(
        [
            sys.executable,
            str(STATUS_MANAGER),
            task_path.name,
            new_status
        ],
        cwd=BASE.parent,
        check=False
    )



def run_complete_workflow():
    print("\n===== RUN COMPLETE AI WORKFLOW =====")
    projects = load_json(PROJECTS_FILE)

    available = [
        p for p in projects
        if isinstance(p, dict) and p.get("exists")
    ] if isinstance(projects, list) else []

    for i, project in enumerate(available, 1):
        print(f"{i}. {project['name']}")
    print("0. General task")

    choice = input("Select project number: ").strip()

    if choice == "0":
        project = None
    elif choice.isdigit() and 1 <= int(choice) <= len(available):
        project = available[int(choice) - 1]["name"]
    else:
        print("Invalid project selection.")
        return

    task = input("Enter task description: ").strip()
    if not task:
        print("Task cannot be empty.")
        return

    command = [sys.executable, str(WORKFLOW), task]
    if project:
        command.extend(["--project", project])

    subprocess.run(command, cwd=BASE.parent, check=False)



def show_task_memory():
    print("\\n===== CLOUD AI TASK MEMORY =====")
    project = input("Project name (Enter for all): ").strip() or None
    status = input("Status (planned/completed/failed/cancelled, Enter for all): ").strip() or None

    if status and status not in {"planned", "completed", "failed", "cancelled"}:
        print("Invalid status.")
        return

    records = search_task(project=project, status=status)

    if not records:
        print("No matching task memory found.")
        return

    for item in records:
        print("\\nTask:", item.get("memory"))
        print("Project:", item.get("project"))
        print("Status:", item.get("status", "unknown"))
        print("Task ID:", item.get("task_id"))
        print("-" * 35)

    print("\\nTotal memory records:", len(records))



def run_memory_maintenance():
    print("\\n===== MEMORY MAINTENANCE =====")
    script = BASE / "memory_maintenance.py"

    if not script.is_file():
        print("ERROR: Memory maintenance script not found.")
        return

    confirm = input("Run memory maintenance? (yes/no): ").strip().casefold()
    if confirm != "yes":
        print("Maintenance cancelled.")
        return

    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=BASE.parent,
        check=False
    )
    print("Maintenance exit code:", result.returncode)



def run_quarantine_task():
    print("\\n===== QUARANTINE SUSPICIOUS TASK =====")
    confirm = input("Quarantine the identified suspicious task? (yes/no): ").strip().casefold()
    if confirm != "yes":
        print("Quarantine cancelled.")
        return
    result = subprocess.run(
        [sys.executable, str(BASE / "quarantine_task.py")],
        cwd=BASE.parent,
        check=False
    )
    print("Quarantine exit code:", result.returncode)


def show_quarantined_tasks():
    show_task_list("quarantined", "QUARANTINED TASKS")


def refresh_projects():
    print("\n===== REFRESHING PROJECTS =====")
    subprocess.run(
        [sys.executable, str(BASE / "project_manager.py")],
        cwd=BASE.parent,
        check=False
    )



def run_self_learning_engine():
    """Run local learning and skill recommendation."""
    import subprocess
    import sys
    from pathlib import Path

    engine = Path(__file__).resolve().parent / "self_learning_engine.py"
    project_root = Path(__file__).resolve().parent.parent

    if not engine.is_file():
        print("ERROR: Learning engine not found.")
        input("Press Enter to continue...")
        return

    print("\n===== CLOUD AI SELF-LEARNING =====")
    result = subprocess.run(
        [sys.executable, str(engine)],
        cwd=str(project_root),
        check=False
    )
    print("\nLearning Engine exit code:", result.returncode)
    input("Press Enter to return to Dashboard...")



def run_smart_skill_matcher():
    """Run Smart Skill Matcher without executing tasks."""
    import subprocess
    import sys
    from pathlib import Path

    matcher = Path(__file__).resolve().parent / "smart_skill_matcher.py"
    root = Path(__file__).resolve().parent.parent

    if not matcher.is_file():
        print("ERROR: Smart Skill Matcher missing.")
        input("Press Enter to continue...")
        return

    result = subprocess.run(
        [sys.executable, str(matcher)],
        cwd=str(root),
        check=False
    )
    print("\\nSmart Skill Matcher exit code:", result.returncode)
    input("Press Enter to return to Dashboard...")


def main():
    while True:
        print("\n================================")
        print("       CLOUD AI DASHBOARD")
        print("================================")
        print("1. View Projects")
        print("2. View Skills")
        print("3. Create New Task Plan")
        print("4. View Pending Tasks")
        print("5. Start Approval Gate")
        print("6. Refresh Project List")
        print("7. View Completed Tasks")
        print("8. Update Task Status")
        print("9. Run Complete AI Workflow")
        print("10. View Task Memory")
        print("11. Memory Maintenance")
        print("12. Quarantine Suspicious Task")
        print("13. View Quarantined Tasks")
        print("14. Run Self-Learning Engine")
        print("15. Smart Skill Matcher")
        print("0. Exit")
        print("================================")

        choice = input("Select: ").strip()

        if choice == "1":
            show_projects()
        elif choice == "2":
            show_skills()
        elif choice == "3":
            create_task_plan()
        elif choice == "4":
            show_pending_tasks()
        elif choice == "5":
            start_approval_gate()
        elif choice == "6":
            refresh_projects()
        elif choice == "7":
            show_completed_tasks()
        elif choice == "8":
            update_task_status()
        elif choice == "9":
            run_complete_workflow()
        elif choice == "10":
            show_task_memory()
        elif choice == "11":
            run_memory_maintenance()
        elif choice == "12":
            run_quarantine_task()
        elif choice == "13":
            show_quarantined_tasks()
        elif choice == "14":
            run_self_learning_engine()
        elif choice == "15":
            run_smart_skill_matcher()
        elif choice == "0":
            print("Cloud AI Dashboard closed.")
            break
        else:
            print("Invalid choice.")

        input("\nPress Enter to continue...")


if __name__ == "__main__":
    main()
