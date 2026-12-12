
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
RECOMMENDATION_FILE = (
    BASE / "learning" / "recommendations" /
    "latest_recommendation.json"
)

def load_latest_recommendation():
    """Read and validate the latest saved recommendation. Read-only."""
    if not RECOMMENDATION_FILE.is_file():
        raise FileNotFoundError(
            f"Recommendation file missing: {RECOMMENDATION_FILE}"
        )

    try:
        with RECOMMENDATION_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read recommendation: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Invalid recommendation format.")

    task = data.get("task_description")
    recommendations = data.get("recommendations")

    if not isinstance(task, str) or not task.strip():
        raise ValueError("Task description missing.")

    if not isinstance(recommendations, list) or not recommendations:
        raise ValueError("No recommendations found.")

    top = recommendations[0]
    if not isinstance(top, dict):
        raise ValueError("Invalid top recommendation.")

    name = top.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Top recommendation skill name missing.")

    if data.get("execution_authorized") is not False:
        raise ValueError("Safety check failed: execution must remain disabled.")

    if data.get("task_created") is not False:
        raise ValueError("Safety check failed: task creation must remain disabled.")

    return data


def get_top_recommendation():
    """Return the highest-ranked skill name."""
    data = load_latest_recommendation()
    return data["recommendations"][0]["name"]


def get_recommendation_summary():
    """Return a compact, read-only summary."""
    data = load_latest_recommendation()
    return {
        "task_description": data["task_description"],
        "top_skill": data["recommendations"][0]["name"],
        "recommendation_count": len(data["recommendations"]),
        "execution_authorized": False,
        "task_created": False,
    }
