from pathlib import Path
import json

HOME = Path.home()

PROJECTS = {
    "TermuxMaster": "TermuxMaster",
    "HindiTTS": "HindiTTS",
    "AI_VIDEO_SYSTEM": "AI_VIDEO_SYSTEM",
    "AI-Video-Studio": "AI-Video-Studio",
    "CartoonReel": "CartoonReel",
    "VideoEdit": "VideoEdit",
    "EVyapar": "EVyapar",
    "chhate_video": "chhate_video",
    "whisper.cpp": "whisper.cpp",
    "android-sdk": "android-sdk",
}

def scan_projects():
    results = []

    for name, folder in PROJECTS.items():
        path = HOME / folder

        results.append({
            "name": name,
            "path": str(path),
            "exists": path.is_dir()
        })

    return results

def main():
    projects = scan_projects()

    config = Path(__file__).parent / "config"
    config.mkdir(exist_ok=True)

    output = config / "projects.json"
    output.write_text(
        json.dumps(projects, indent=2),
        encoding="utf-8"
    )

    print("\n===== CLOUD AI PROJECT MANAGER =====")

    for p in projects:
        status = "FOUND" if p["exists"] else "MISSING"
        print(f'{p["name"]:20} {status}')

    print("\nTotal Projects:", len(projects))
    print("Saved:", output)

if __name__ == "__main__":
    main()
