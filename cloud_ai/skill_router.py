from pathlib import Path
import json
import argparse

BASE = Path(__file__).resolve().parent
SKILL_FILE = BASE / "skills.json"

def load_skills():
    with SKILL_FILE.open(encoding="utf-8") as f:
        return json.load(f)

def find_skills(command, project=None):
    command = command.lower()
    skills = load_skills()
    matches = []

    for name, skill in skills.items():
        keywords = [x.lower() for x in skill.get("keywords", [])]
        allowed_projects = skill.get("projects", [])

        project_allowed = (
            project is None
            or "all" in allowed_projects
            or project in allowed_projects
        )

        if project_allowed and any(word in command for word in keywords):
            matches.append({
                "skill": name,
                "description": skill.get("description", ""),
                "projects": allowed_projects
            })

    return matches

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("task", help="Task description")
    parser.add_argument("--project", default=None)
    args = parser.parse_args()

    matches = find_skills(args.task, args.project)

    print("\n===== CLOUD AI SKILL ROUTER =====")
    print("Task:", args.task)
    print("Project:", args.project or "All projects")

    for item in matches:
        print("\nSkill:", item["skill"])
        print("Purpose:", item["description"])
        print("Projects:", ", ".join(item["projects"]))

    print("\nTotal matching skills:", len(matches))

if __name__ == "__main__":
    main()
