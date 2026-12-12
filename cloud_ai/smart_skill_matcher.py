
import json
import re
import os
import shutil
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent
PROFILE = BASE / "learning" / "skill_performance.json"
OUTPUT = BASE / "learning" / "recommendations" / "latest_recommendation.json"

STOP = {
    "the", "and", "for", "with", "from", "this", "that",
    "task", "check", "create", "make", "use", "project",
    "a", "an", "to", "of", "in", "is", "my", "new"
}


def intent_fit(task, skill_name, description=""):
    """
    Generalized intent scoring.
    Uses task actions, skill metadata and object relevance.
    No project-specific or video-specific ranking rules.
    """
    import re

    STOP = {
        "the", "a", "an", "and", "or", "to", "for", "of",
        "in", "on", "with", "my", "me", "this", "that",
        "please", "task", "work", "do", "it", "is", "are",
        "be", "from", "by", "as", "at", "into", "your"
    }

    ACTION_GROUPS = {
        "inspect": {
            "check", "checker", "inspect", "verify", "validate",
            "monitor", "audit", "review", "examine", "status"
        },
        "create": {
            "create", "creator", "generate", "generator", "produce",
            "build", "make", "develop", "compose", "write"
        },
        "edit": {
            "edit", "editor", "modify", "change", "update",
            "revise", "correct", "improve", "customize"
        },
        "plan": {
            "plan", "planner", "organize", "organizer", "schedule",
            "arrange", "coordinate", "design"
        },
        "manage": {
            "manage", "manager", "management", "control",
            "administer", "track", "handle", "maintain"
        },
        "search": {
            "search", "find", "lookup", "discover", "locate",
            "retrieve", "fetch", "collect"
        },
        "analyze": {
            "analyze", "analysis", "evaluate", "assess",
            "compare", "diagnose", "measure", "calculate"
        },
        "convert": {
            "convert", "converter", "transform", "translate",
            "transcribe", "encode", "decode"
        },
        "install": {
            "install", "installer", "setup", "configure",
            "configuration", "deploy", "initialize"
        },
        "test": {
            "test", "tester", "testing", "debug", "debugger",
            "troubleshoot", "benchmark"
        },
        "backup": {
            "backup", "restore", "recover", "archive"
        },
        "remove": {
            "remove", "delete", "clean", "clear", "uninstall"
        },
        "execute": {
            "run", "execute", "launch", "start", "process"
        },
        "secure": {
            "secure", "protect", "sanitize", "permission",
            "authorize", "authenticate"
        }
    }

    ACTION_LOOKUP = {}
    for group, words in ACTION_GROUPS.items():
        for word in words:
            ACTION_LOOKUP[word] = group

    def tokenize(value):
        value = str(value or "").lower()
        parts = re.findall(r"[a-z0-9]+", value)
        return {
            word for word in parts
            if len(word) > 1 and word not in STOP
        }

    def actions(words):
        return {
            ACTION_LOOKUP[word]
            for word in words
            if word in ACTION_LOOKUP
        }

    task_words = tokenize(task)
    skill_words = tokenize(
        str(skill_name or "").replace("_", " ") + " " +
        str(description or "")
    )

    task_actions = actions(task_words)
    skill_actions = actions(skill_words)

    task_objects = task_words - {
        word for word in task_words if word in ACTION_LOOKUP
    }
    skill_objects = skill_words - {
        word for word in skill_words if word in ACTION_LOOKUP
    }

    if task_objects:
        object_score = (
            len(task_objects & skill_objects) /
            len(task_objects)
        ) * 30
    else:
        object_score = 0

    if task_actions and skill_actions:
        if task_actions & skill_actions:
            action_score = 70
        else:
            action_score = -30
    else:
        action_score = 0

    name_words = tokenize(str(skill_name or "").replace("_", " "))
    name_bonus = min(
        10,
        len(task_words & name_words) * 5
    )

    return round(
        max(-100, min(100, action_score + object_score + name_bonus)),
        2
    )

def tokens(value):
    return {
        x for x in re.findall(r"[a-zA-Z0-9_]+", str(value).lower())
        if len(x) > 1 and x not in STOP
    }

def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None

def add_skill(catalog, name, description="", examples=None,
              completed=0, failed=0):
    if not name:
        return
    name = str(name).strip()
    if not name:
        return

    key = name.lower()
    item = catalog.setdefault(key, {
        "name": name,
        "description": "",
        "examples": [],
        "completed": 0,
        "failed": 0,
        "historical_data": False
    })

    if description:
        item["description"] = str(description)

    if isinstance(examples, list):
        item["examples"].extend(
            str(x) for x in examples if x
        )

    item["completed"] = max(item["completed"], int(completed or 0))
    item["failed"] = max(item["failed"], int(failed or 0))
    item["historical_data"] = (
        item["completed"] + item["failed"] > 0
    )

def load_catalog():
    catalog = {}

    profile = read_json(PROFILE)
    if isinstance(profile, dict):
        for name, data in profile.get("skills", {}).items():
            if isinstance(data, dict):
                add_skill(
                    catalog, name,
                    data.get("description", ""),
                    data.get("successful_task_examples", []),
                    data.get("completed", 0),
                    data.get("failed", 0)
                )

    # Read common JSON skill registries when present.
    candidates = [
        BASE / "skills.json",
        BASE / "skill_library.json",
        BASE / "skills" / "skills.json",
        BASE / "skills" / "registry.json"
    ]

    for path in candidates:
        data = read_json(path)
        if isinstance(data, dict):
            entries = data.get("skills", data)
        else:
            entries = data

        if isinstance(entries, dict):
            entries = [
                dict(value, name=value.get("name", key))
                if isinstance(value, dict) else {"name": key}
                for key, value in entries.items()
            ]

        if isinstance(entries, list):
            for entry in entries:
                if isinstance(entry, dict):
                    add_skill(
                        catalog,
                        entry.get("name"),
                        entry.get("description", ""),
                        entry.get("examples", [])
                    )

    # Discover additional skill module names.
    skill_dir = BASE / "skills"
    if skill_dir.is_dir():
        for path in skill_dir.rglob("*.py"):
            if path.name != "__init__.py":
                add_skill(catalog, path.stem.replace("_", " "))

    return catalog

def atomic_save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )
    os.replace(temp, path)



def recommend_for_task(task, limit=3):
    """Return ranked recommendations without prompting or saving."""
    query = tokens(task)
    if not query:
        return []

    ranked = []
    for item in load_catalog().values():
        reference = tokens(
            item["name"] + " " + item["description"] + " " +
            " ".join(item["examples"])
        )
        overlap = query & reference
        lexical = len(overlap) / len(query) * 100

        total = item["completed"] + item["failed"]
        performance = item["completed"] / total * 100 if total else None
        score = lexical * 0.80 + performance * 0.20 if performance is not None else lexical

        ranked.append({
            "name": item["name"],
            "intent_fit": intent_fit(task, item["name"], item["description"]),
            "match_score": round(score, 2),
            "keyword_match": round(lexical, 2),
            "matched_keywords": sorted(overlap),
        })

    ranked.sort(
        key=lambda x: (x["intent_fit"], x["match_score"], x["keyword_match"]),
        reverse=True,
    )
    return [x for x in ranked if x["keyword_match"] > 0][:limit]


def main():
    print("\n" + "=" * 52)
    print("          CLOUD AI SMART SKILL MATCHER")
    print("=" * 52)

    catalog = load_catalog()

    print("Available skills discovered:", len(catalog))
    if not catalog:
        print("SKILL GAP: No skill definitions found.")
        return

    task = input("\nEnter the new task description: ").strip()
    if not task:
        print("No task entered. Exiting safely.")
        return

    query = tokens(task)
    if not query:
        print("Not enough meaningful keywords.")
        return

    ranked = []

    for item in catalog.values():
        reference = tokens(
            item["name"] + " " + item["description"] + " " +
            " ".join(item["examples"])
        )

        overlap = query & reference
        lexical = len(overlap) / len(query) * 100

        total = item["completed"] + item["failed"]
        performance = (
            item["completed"] / total * 100 if total else None
        )

        # Historical performance adjusts ranking only when known.
        score = (
            lexical * 0.80 + performance * 0.20
            if performance is not None else lexical
        )

        ranked.append({
            "name": item["name"],
            "intent_fit": intent_fit(task, item["name"], item["description"]),
            "match_score": round(score, 2),
            "keyword_match": round(lexical, 2),
            "historical_success_percent": (
                round(performance, 2)
                if performance is not None else None
            ),
            "completed": item["completed"],
            "failed": item["failed"],
            "matched_keywords": sorted(overlap)
        })

    ranked.sort(
        key=lambda x: (x["intent_fit"], x["match_score"], x["keyword_match"]),
        reverse=True
    )

    useful = [x for x in ranked if x["keyword_match"] > 0]
    gap = not useful or useful[0]["keyword_match"] < 20

    print("\n===== MATCH RESULTS =====")

    for item in useful[:3]:
        history = (
            str(item["historical_success_percent"]) + "%"
            if item["historical_success_percent"] is not None
            else "No history"
        )
        print(
            "\nSkill:", item["name"],
            "\nMatch:", item["match_score"], "%",
            "\nKeyword relevance:", item["keyword_match"], "%",
            "\nHistorical success:", history,
            "\nIntent fit:", item["intent_fit"],
            "\nMatched keywords:", ", ".join(item["matched_keywords"])
        )

    if gap:
        print("\nSKILL GAP DETECTED")
        print("No sufficiently relevant skill was found.")
        print("A new skill may need to be designed and reviewed.")
        recommendations = []
    else:
        recommendations = useful[:3]
        print("\nTOP RECOMMENDATION:", recommendations[0]["name"])

    result = {
        "created_at": datetime.now().astimezone().isoformat(),
        "task_description": task,
        "skill_gap_detected": gap,
        "recommendations": recommendations,
        "execution_authorized": False,
        "task_created": False
    }

    confirm = input(
        "\nSave this recommendation to learning memory? (yes/no): "
    ).strip().lower()

    if confirm == "yes":
        if OUTPUT.exists():
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup = OUTPUT.with_name(
                OUTPUT.stem + ".backup_" + stamp + OUTPUT.suffix
            )
            shutil.copy2(OUTPUT, backup)
            print("Recommendation backup:", backup.name)

        atomic_save(OUTPUT, result)
        saved = read_json(OUTPUT)

        if saved and saved.get("task_description") == task:
            print("RECOMMENDATION SAVE: PASS")
            print("READBACK VERIFICATION: PASS")
            print("Saved:", OUTPUT)
        else:
            print("VERIFICATION FAILED")
    else:
        print("Recommendation not saved.")

    print("\nTask execution: DISABLED")
    print("Automatic skill creation: DISABLED")
    print("Original tasks and memory: NOT MODIFIED")
    print("\nSMART SKILL MATCHER COMPLETED")

if __name__ == "__main__":
    main()
