import json
import argparse
import sys
from pathlib import Path
from datetime import datetime
from memory import remember_task, search_task
from smart_skill_matcher import recommend_for_task

BASE = Path(__file__).resolve().parent
SKILLS_FILE = BASE / "skills.json"
TASKS_DIR = BASE / "tasks"


def normalize(text):
    return " ".join(text.casefold().split())


def find_duplicate(task, project):
    TASKS_DIR.mkdir(exist_ok=True)

    for path in sorted(TASKS_DIR.glob("task_*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue

        same_task = normalize(data.get("task", "")) == normalize(task)
        same_project = data.get("project") == project
        pending = data.get("status") == "planned"

        if same_task and same_project and pending:
            return path

    return None


def find_completed_task(task, project):
    records = search_task(
        task_text=task,
        project=project or "general",
        status="completed"
    )

    for record in records:
        memory_text = str(record.get("memory", ""))
        if normalize(task) in normalize(memory_text):
            return record

    return None




def apply_saved_recommendation(task, project, skills, recommendations):
    """
    Give an exact-task saved recommendation priority in the displayed list.
    Never auto-select a skill or create a task.
    """
    if not isinstance(recommendations, list) or not recommendations:
        return recommendations

    try:
        from recommendation_reader import load_latest_recommendation

        saved = load_latest_recommendation()

        if saved.get("execution_authorized") is not False:
            print("Saved recommendation skipped: execution safety check failed.")
            return recommendations

        if saved.get("task_created") is not False:
            print("Saved recommendation skipped: task safety check failed.")
            return recommendations

        def normalize(value):
            return " ".join(str(value).lower().split())

        if normalize(task) != normalize(saved.get("task_description", "")):
            return recommendations

        saved_items = saved.get("recommendations", [])
        if not saved_items or not isinstance(saved_items[0], dict):
            return recommendations

        skill_name = saved_items[0].get("name")
        if not isinstance(skill_name, str) or not skill_name.strip():
            return recommendations

        # Approved registry validation.
        registered = skills.get(skill_name)
        if not isinstance(registered, dict):
            print("Saved recommendation skipped: skill is not approved.")
            return recommendations

        # Project permission validation.
        allowed = registered.get("projects", [])
        permitted = (
            project is None
            or "all" in allowed
            or project in allowed
        )

        if not permitted:
            print("Saved recommendation skipped: project permission denied.")
            return recommendations

        # Only reorder a skill already present in current live recommendations.
        index = next(
            (
                i for i, item in enumerate(recommendations)
                if isinstance(item, dict)
                and item.get("name") == skill_name
            ),
            None
        )

        if index is None:
            print("Saved recommendation skipped: not in current recommendations.")
            return recommendations

        if index > 0:
            recommendations.insert(0, recommendations.pop(index))

        print("Saved recommendation exact-task match: PASS")
        print("Approved skill validation: PASS")
        print("Project permission: PASS")
        print("Saved skill priority:", skill_name)
        print("Manual user selection: REQUIRED")

    except Exception as exc:
        # Reader failure must never break normal task planning.
        print("Saved recommendation bridge safely skipped:", exc)

    return recommendations

def create_plan(task, project=None):
    completed = find_completed_task(task, project)

    if completed:
        print("\\n===== COMPLETED TASK FOUND IN MEMORY =====")
        print("Task:", task)
        print("Project:", project or "General")
        print("Previous task ID:", completed.get("task_id"))
        print("Previous result:", completed.get("memory"))
        print("Status: COMPLETED")
        print("No new task was created.")
        print("Create a new task only when a fresh check is requested.")
        return 5

    duplicate = find_duplicate(task, project)

    if duplicate:
        print("\n===== DUPLICATE TASK DETECTED =====")
        print("Task:", task)
        print("Project:", project or "General")
        print("Existing task:", duplicate.name)
        print("Status: PLANNED")
        print("New task was NOT created.")
        return 4

    with open(SKILLS_FILE, "r", encoding="utf-8") as f:
        skills = json.load(f)

    # SMART TASK PLANNING INTEGRATION
    recommendations = recommend_for_task(task, limit=3)
    # SMART_SAVED_RECOMMENDATION_BRIDGE_V1
    recommendations = apply_saved_recommendation(
        task, project, skills, recommendations
    )
    selected_info = None

    if recommendations:
        print("\n===== SMART SKILL RECOMMENDATIONS =====")
        for index, item in enumerate(recommendations, 1):
            print(
                f"{index}. {item['name']} | "
                f"Match: {item['match_score']}% | "
                f"Intent: {item['intent_fit']}"
            )

        print("0. Use existing automatic keyword matching")
        choice = input("Select recommended skill: ").strip()

        if choice.isdigit() and 1 <= int(choice) <= len(recommendations):
            candidate = recommendations[int(choice) - 1]["name"]
            registered = skills.get(candidate)

            if isinstance(registered, dict):
                allowed = registered.get("projects", [])
                permitted = (
                    project is None or "all" in allowed or project in allowed
                )
                if permitted:
                    selected_info = {
                        "name": candidate,
                        "description": registered.get("description", ""),
                        "projects": allowed,
                    }
                else:
                    print("Skill is not permitted for this project.")
            else:
                print("Skill is not in the approved registry.")
        elif choice != "0":
            print("Invalid selection; using automatic matching.")

    command = task.lower()
    matched = []

    for name, info in skills.items():
        keywords = info.get("keywords", [])
        allowed_projects = info.get("projects", [])

        project_allowed = (
            project is None
            or "all" in allowed_projects
            or project in allowed_projects
        )

        if project_allowed and any(
            word.lower() in command for word in keywords
        ):
            matched.append({
                "name": name,
                "description": info.get("description", ""),
                "projects": info.get("projects", [])
            })

    if selected_info and not any(
        item.get("name") == selected_info["name"] for item in matched
    ):
        matched.insert(0, selected_info)

    steps = [
        "Understand the requested task.",
        "Check the relevant project and its current status.",
        "Prepare the required changes or solution.",
        "Review the proposed solution.",
        "Wait for user approval before making changes."
    ]

    if matched:
        steps.insert(
            1,
            "Use these skills: " + ", ".join(s["name"] for s in matched)
        )
    else:
        steps.insert(1, "No specific skill matched; manual review is needed.")

    plan = {
        "created_at": datetime.now().astimezone().isoformat(),
        "task": task,
        "project": project,
        "status": "planned",
        "matched_skills": matched,
        "steps": steps,
        "execution_enabled": False
    }

    TASKS_DIR.mkdir(exist_ok=True)
    filename = datetime.now().strftime("task_%Y%m%d_%H%M%S_%f") + ".json"
    output = TASKS_DIR / filename

    with output.open("w", encoding="utf-8") as f:
        json.dump(plan, f, indent=4, ensure_ascii=False)

    remember_task(
        "Task planned: " + task,
        project or "general",
        filename,
        "planned"
    )

    print("\n===== CLOUD AI TASK PLANNER =====")
    print("Task:", task)
    print("Project:", project or "Not specified")
    print("Matched skills:", len(matched))

    for skill in matched:
        print("-", skill["name"])

    print("\n===== PLAN STEPS =====")
    for i, step in enumerate(steps, 1):
        print(f"{i}. {step}")

    print("\nStatus: PLANNED")
    print("Execution: DISABLED")
    print("Saved:", output)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("task", help="Task description")
    parser.add_argument("--project", help="Project name", default=None)
    args = parser.parse_args()

    sys.exit(create_plan(args.task, args.project) or 0)
