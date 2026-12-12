import sys
import json
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
OUTPUT = BASE / "output"
LOGS = BASE / "logs"

def check_video(name):
    folder = OUTPUT / name
    log = LOGS / ("fruits_run.log" if name == "fruits_1" else f"{name}_run.log")

    print("\n===== CLOUD AI VIDEO STATUS =====")
    print("Video:", name)

    required = [
        "script.txt", "voice.mp3",
        "thumbnail.jpg", "video.mp4", "final.mp4"
    ]

    missing = []

    for filename in required:
        path = folder / filename
        if path.is_file() and path.stat().st_size > 0:
            print(f"[OK] {filename}: {path.stat().st_size} bytes")
        else:
            print(f"[MISSING] {filename}")
            missing.append(filename)

    print("\n===== VIDEO INFORMATION =====")
    final = folder / "final.mp4"
    video_info_ok = False

    if final.is_file() and final.stat().st_size > 0:
        try:
            result = subprocess.run(
                [
                    "ffprobe", "-v", "error",
                    "-show_entries",
                    "format=duration,size:stream=codec_name,width,height",
                    "-of", "json", str(final)
                ],
                capture_output=True, text=True, timeout=30
            )

            if result.returncode == 0:
                data = json.loads(result.stdout)
                print(json.dumps(data, indent=2))
                video_info_ok = True
            else:
                print("ffprobe error:", result.stderr)
        except Exception as e:
            print("Video information error:", e)
    else:
        print("Final video unavailable.")

    print("\n===== RUN LOG =====")
    log_done = False
    log_error = False

    if log.is_file():
        lines = log.read_text(
            encoding="utf-8", errors="replace"
        ).splitlines()

        for line in lines[-15:]:
            print(line)

        log_done = any("DONE " + name in x for x in lines)
        log_error = any("ERROR" in x or "FAILED" in x for x in lines)
    else:
        print("Run log not found.")

    print("\n===== MASTER PROCESS =====")
    result = subprocess.run(
        ["pgrep", "-af", "[m]aster.py"],
        capture_output=True, text=True
    )
    master_running = result.returncode == 0
    print(result.stdout.strip() if master_running else "Master not running.")

    print("\n===== FINAL STATUS =====")
    if not missing and video_info_ok and log_done and not log_error:
        print("COMPLETED")
    elif log_error:
        print("ERROR")
    else:
        print("INCOMPLETE")

    print("Master running:", master_running)
    print("Checker mode: READ ONLY")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python cloud_ai/video_status_checker.py VIDEO_NAME")
        sys.exit(1)

    check_video(sys.argv[1])
