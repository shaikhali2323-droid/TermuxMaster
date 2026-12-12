import os
import sys
import time
import signal
import socket
import subprocess
import urllib.parse
import html
import csv
import shutil
import re
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler

H = Path.home()
ROOT = H / "TermuxMaster"
LOG = ROOT / "logs"
OUTPUT = ROOT / "output"

VE = H / "VideoEdit"
AI = H / "AI_VIDEO_SYSTEM"
EV = H / "EVyapar"
TTS = H / "HindiTTS"
STUDIO = H / "AI-Video-Studio"
CARTOON = H / "CartoonReel"
CHHATE = H / "chhate_video"
WHISPER = H / "whisper.cpp"

WATCH = VE / "auto_watch.py"
AI_SCRIPT = AI / "scripts" / "ai_shorts_pro.py"
EV_SCRIPT = EV / "app.py"

PORT = 8765
RUN_SCRIPT = ROOT / "run.sh"
CSV_FILE = ROOT / "videos.csv"
GALLERY = H / "storage/shared/Movies/AI_VIDEO"

LOG.mkdir(parents=True, exist_ok=True)
OUTPUT.mkdir(parents=True, exist_ok=True)


def processes(script):
    found = []
    try:
        for p in Path("/proc").iterdir():
            if not p.name.isdigit():
                continue
            try:
                cmd = (p / "cmdline").read_bytes().replace(b"\0", b" ").decode(
                    errors="ignore"
                )
                if script in cmd and int(p.name) != os.getpid():
                    found.append(int(p.name))
            except (OSError, ValueError):
                pass
    except OSError:
        pass
    return found


def running(script):
    return bool(processes(str(script)))


def port_open(port):
    s = socket.socket()
    s.settimeout(0.4)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()


def start_script(script, cwd, logfile, *args):
    script = Path(script)
    cwd = Path(cwd)

    if not script.exists():
        return "File not found: " + str(script)

    if running(script.name):
        return script.name + " is already running."

    try:
        with open(LOG / logfile, "a", encoding="utf-8") as log:
            log.write("\n\n===== Started: " + time.ctime() + " =====\n")
            subprocess.Popen(
                [sys.executable, str(script), *args],
                cwd=str(cwd),
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True
            )
        return script.name + " started."
    except Exception as e:
        return "Start error: " + str(e)


def stop_script(script):
    pids = processes(Path(script).name)
    stopped = 0
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
            stopped += 1
        except OSError:
            pass
    return f"Stop signal sent to {stopped} process(es)."


def count_files(folder, pattern):
    try:
        return len(list(Path(folder).glob(pattern)))
    except OSError:
        return 0


def safe_job_name(title):
    return title.replace(" ", "_").replace("/", "_")


def job_is_running(title):
    safe = safe_job_name(title)
    try:
        for proc in Path("/proc").iterdir():
            if not proc.name.isdigit() or int(proc.name) == os.getpid():
                continue
            try:
                cmd = (proc / "cmdline").read_bytes().replace(
                    b"\\0", b" "
                ).decode(errors="ignore")
                if str(RUN_SCRIPT) in cmd and title in cmd:
                    return True
            except OSError:
                pass
    except OSError:
        pass
    return False


def video_jobs():
    jobs = []
    if not CSV_FILE.exists():
        return jobs
    try:
        with CSV_FILE.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                title = row.get("title", "").strip()
                topic = row.get("topic", "").strip()
                if title:
                    jobs.append((title, topic))
    except Exception:
        pass
    return jobs


def job_status(title):
    folder = OUTPUT / safe_job_name(title)
    final = folder / "final.mp4"
    if job_is_running(title):
        return "Running"
    if final.is_file() and final.stat().st_size > 0:
        return "Completed"
    log_file = LOG / ("job_" + safe_job_name(title) + ".log")
    if log_file.exists() and "FAIL" in log_file.read_text(
        encoding="utf-8", errors="replace"
    )[-5000:]:
        return "Failed"
    return "Pending"


def start_video_job(title, topic):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", title):
        return "Title must use only letters, numbers, _ or -."
    if not topic:
        return "Please enter a video topic."
    if job_is_running(title):
        return title + " is already running."
    folder = OUTPUT / safe_job_name(title)
    final = folder / "final.mp4"
    if final.exists() and final.stat().st_size > 0:
        return title + " already has a final video. Choose a new title."

    # Register new dashboard jobs so they appear in the Status list.
    existing_titles = {name for name, _ in video_jobs()}
    if title not in existing_titles:
        try:
            needs_header = (
                not CSV_FILE.exists() or CSV_FILE.stat().st_size == 0
            )
            with CSV_FILE.open("a", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=["title", "topic"])
                if needs_header:
                    writer.writeheader()
                writer.writerow({"title": title, "topic": topic})
        except Exception as e:
            return "Could not register video job: " + str(e)

    logfile = LOG / ("job_" + safe_job_name(title) + ".log")
    try:
        with logfile.open("a", encoding="utf-8") as out:
            out.write("\\n===== Dashboard job started: " + time.ctime() + " =====\\n")
            subprocess.Popen(
                ["bash", str(RUN_SCRIPT), title, topic],
                cwd=str(ROOT), stdin=subprocess.DEVNULL,
                stdout=out, stderr=subprocess.STDOUT,
                start_new_session=True
            )
        return title + " generation started."
    except Exception as e:
        return "Generation error: " + str(e)


def save_video(title):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", title):
        return "Invalid video title."
    folder = OUTPUT / safe_job_name(title)
    video = folder / "final.mp4"
    thumb = folder / "thumbnail.jpg"
    if not video.is_file() or video.stat().st_size == 0:
        return "Final video is not ready yet."
    if not thumb.is_file() or thumb.stat().st_size == 0:
        return "Thumbnail is missing."
    try:
        GALLERY.mkdir(parents=True, exist_ok=True)
        shutil.copy2(video, GALLERY / (safe_job_name(title) + "_final.mp4"))
        shutil.copy2(thumb, GALLERY / (safe_job_name(title) + "_thumbnail.jpg"))
        return title + " saved to Gallery."
    except Exception as e:
        return "Save error: " + str(e)


def system_info():
    disk = "Unavailable"
    ram = "Unavailable"

    try:
        result = subprocess.run(
            ["df", "-h", str(H)],
            capture_output=True, text=True, timeout=5
        )
        lines = result.stdout.strip().splitlines()
        if len(lines) > 1:
            parts = lines[-1].split()
            disk = f"{parts[2]} used / {parts[1]} total ({parts[4]} used)"
    except Exception:
        pass

    try:
        result = subprocess.run(
            ["free", "-h"],
            capture_output=True, text=True, timeout=5
        )
        for line in result.stdout.splitlines():
            if line.lower().startswith("mem:"):
                parts = line.split()
                ram = f"{parts[2]} used / {parts[1]} total"
                break
    except Exception:
        pass

    return disk, ram


def project_card(name, folder, description, state=None):
    exists = Path(folder).exists()
    status = state if state else ("Available" if exists else "Folder missing")
    color = "#16a34a" if exists else "#dc2626"
    return f"""
    <div class="card">
      <div class="project">{html.escape(name)}</div>
      <div class="desc">{html.escape(description)}</div>
      <div class="status" style="color:{color}">{html.escape(status)}</div>
    </div>
    """


def page(message=""):
    disk, ram = system_info()

    watcher = "Running" if running("auto_watch.py") else "Stopped"
    ai_status = "Running" if running("ai_shorts_pro.py") else "Stopped"
    ev_status = "Running" if running("app.py") or port_open(5000) else "Stopped"

    row_count = count_files(VE / "Row", "*.mp4")
    style_count = count_files(VE / "Style", "*.mp4")
    export_count = count_files(VE / "Export", "*.mp4")
    ai_count = count_files(AI, "*.mp4")

    cards = [
        project_card("Hindi TTS", TTS, "Text to speech and voice generation"),
        project_card("AI Video Studio", STUDIO, "Remotion video project"),
        project_card("AI Video System", AI, "AI Shorts generation", ai_status),
        project_card("VideoEdit", VE, "Video editing automation", watcher),
        project_card("E-Vyapar", EV, "Flask website", ev_status),
        project_card("CartoonReel", CARTOON, "Cartoon frame project"),
        project_card("Chhate Video", CHHATE, "Video generation project"),
        project_card("Whisper.cpp", WHISPER, "Local audio transcription")
    ]

    jobs_html = ""
    for title, topic in video_jobs():
        status = job_status(title)
        color = {
            "Completed": "#16a34a",
            "Running": "#eab308",
            "Failed": "#dc2626",
            "Pending": "#94a3b8"
        }.get(status, "#94a3b8")
        jobs_html += f"""
        <div class="card">
          <b>{html.escape(title)}</b>
          <div class="desc">{html.escape(topic)}</div>
          <div class="status" style="color:{color}">{html.escape(status)}</div>
          <a href="/?action=job_save&title={urllib.parse.quote(title)}">
            <button class="secondary" type="button">Save to Gallery</button>
          </a>
        </div>
        """

    safe_message = html.escape(message)

    return f"""<!doctype html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#101827">
<title>Termux Master Control</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#0b1220;color:#e5e7eb;font-family:Arial,sans-serif}}
header{{padding:22px 16px;background:#111c30;border-bottom:1px solid #26364f}}
h1{{font-size:23px;margin:0 0 6px}}
.sub{{color:#9ca3af;font-size:13px}}
main{{max-width:950px;margin:auto;padding:15px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}}
.card{{background:#152238;border:1px solid #2a3b55;border-radius:13px;padding:15px}}
.project{{font-size:17px;font-weight:bold;margin-bottom:8px}}
.desc{{font-size:13px;color:#aab6c8;min-height:32px}}
.status{{font-size:13px;margin-top:10px;font-weight:bold}}
h2{{font-size:18px;margin:23px 0 12px}}
button{{border:0;border-radius:9px;padding:12px 15px;font-weight:bold;background:#2563eb;color:white;margin:4px 3px;cursor:pointer}}
.stop{{background:#b91c1c}}
.secondary{{background:#334155}}
input{{width:100%;padding:13px;border-radius:9px;border:1px solid #475569;background:#0f172a;color:white;margin:6px 0}}
.info{{background:#152238;padding:14px;border-radius:12px;margin:10px 0;line-height:1.8}}
.notice{{background:#164e63;padding:12px;border-radius:9px;margin:12px 0}}
a{{color:#93c5fd}}
small{{color:#9ca3af}}
</style>
</head>
<body>
<header>
<h1>⚡ Termux Master Control</h1>
<div class="sub">Mobile Project Dashboard · 127.0.0.1:{PORT}</div>
</header>
<main>

{f'<div class="notice">{safe_message}</div>' if message else ''}

<h2>System Health</h2>
<div class="info">
<b>Storage:</b> {html.escape(disk)}<br>
<b>RAM:</b> {html.escape(ram)}<br>
<b>VideoEdit Row:</b> {row_count} videos<br>
<b>VideoEdit Style:</b> {style_count} videos<br>
<b>VideoEdit Export:</b> {export_count} videos<br>
<b>AI Video files:</b> {ai_count} videos
</div>

<h2>Project Status</h2>
<div class="grid">
{''.join(cards)}
</div>

<h2>AI Video Manager</h2>
<div class="card">
<form method="get">
<input type="hidden" name="action" value="job_start">
<input name="title" placeholder="Video ID e.g. fruits_2" required>
<input name="topic" placeholder="Video topic e.g. vegetables for kids" required>
<button type="submit">▶ Generate Video</button>
</form>
</div>
<div class="grid">
{jobs_html if jobs_html else '<div class="card">No videos found in videos.csv</div>'}
</div>

<h2>AI Shorts</h2>
<div class="card">
<form method="get">
<input type="hidden" name="action" value="ai_start">
<input name="topic" placeholder="Enter AI Shorts topic">
<button type="submit">▶ Generate AI Short</button>
</form>
<a href="/?action=ai_stop"><button class="stop" type="button">Stop AI Shorts</button></a>
</div>

<h2>VideoEdit Controls</h2>
<div class="card">
{videoedit_dashboard_panel()}
<a href="/?action=watch_start"><button>▶ Start Watcher</button></a>
<a href="/?action=watch_stop"><button class="stop">■ Stop Watcher</button></a>
<a href="/?action=watch_status"><button class="secondary">Check Status</button></a>
</div>

<h2>E-Vyapar Controls</h2>
<div class="card">
<a href="/?action=ev_start"><button>▶ Start Website</button></a>
<a href="/?action=ev_stop"><button class="stop">■ Stop Website</button></a>
<small>Website launch uses the existing EVyapar/app.py.</small>
</div>

<h2>Logs</h2>
<div class="card">
<a href="/?action=batch_start"><button>▶ Run Batch (videos.csv)</button></a>
<a href="/?action=batch_status"><button class="secondary">Batch Progress</button></a>
<a href="/?action=logs"><button class="secondary">View Recent Logs</button></a>
<a href="/"><button class="secondary">Refresh Dashboard</button></a>
</div>

<div class="info">
<b>Output folder:</b><br>
<small>{html.escape(str(OUTPUT))}</small><br><br>
<b>Logs folder:</b><br>
<small>{html.escape(str(LOG))}</small>
</div>

</main>
</body>
</html>"""



# TM_ADVANCED_INPUT_MANAGER_V1
from advanced_input_manager import dashboard_panel as _tm_input_panel
from advanced_input_manager import handle_upload as _tm_handle_upload

_tm_original_page = page
def page(message=""):
    return _tm_original_page(message) + _tm_input_panel()



# VIDEOEDIT_DASHBOARD_PANEL_V1
def videoedit_dashboard_panel():
    import html
    from pathlib import Path

    base = Path.home() / "storage" / "shared" / "VideoEdit"
    folders = {
        "Row": base / "Row",
        "Style": base / "Style",
        "Export": base / "Export",
    }
    extensions = {
        ".mp4", ".mov", ".mkv", ".avi", ".webm",
        ".jpg", ".jpeg", ".png", ".webp",
        ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac",
        ".txt", ".srt"
    }

    counts = {}
    for name, folder in folders.items():
        try:
            counts[name] = sum(
                1 for f in folder.rglob("*")
                if f.is_file() and f.suffix.lower() in extensions
            )
        except Exception:
            counts[name] = "Unavailable"

    try:
        watcher_state = "RUNNING" if running("auto_watch.py") else "STOPPED"
    except Exception:
        watcher_state = "UNKNOWN"

    log_candidates = [
        Path.home() / "TermuxMaster" / "logs" / "video_watch.log",
        Path.home() / "TermuxMaster" / "video_watch.log",
        Path.home() / "VideoEdit" / "video_watch.log",
    ]
    log_text = "No watcher log found yet."
    for log in log_candidates:
        try:
            if log.is_file():
                lines = log.read_text(errors="replace").splitlines()
                log_text = "\n".join(lines[-8:]) or "Log is empty."
                break
        except Exception:
            pass

    try:
        exports = sorted(
            (f for f in folders["Export"].iterdir()
             if f.is_file() and f.suffix.lower() == ".mp4"),
            key=lambda f: f.stat().st_mtime,
            reverse=True
        )[:6]
        export_html = "".join(
            "<div style='padding:5px 0;border-bottom:1px solid #334155'>"
            + html.escape(f.name) + "</div>"
            for f in exports
        ) or "<div>No exported videos yet.</div>"
    except Exception:
        export_html = "Export folder unavailable."

    status_color = "#16a34a" if watcher_state == "RUNNING" else "#f59e0b"

    return (
        "<section style='background:#111827;color:#f8fafc;padding:16px;"
        "border:1px solid #334155;border-radius:14px;margin:14px 0'>"
        "<h2>VideoEdit Live Monitor</h2>"
        "<div style='font-weight:bold;color:" + status_color + "'>"
        "Watcher: " + html.escape(watcher_state) + "</div>"
        "<div style='display:flex;gap:10px;flex-wrap:wrap;margin:14px 0'>"
        + "".join(
            "<div style='background:#1e293b;padding:12px;border-radius:9px;"
            "min-width:85px'><b>" + name + "</b><br><span style='font-size:23px'>"
            + html.escape(str(counts[name])) + "</span><br><small>files</small></div>"
            for name in ("Row", "Style", "Export")
        )
        + "</div><h3>Latest Export Videos</h3>"
        + export_html
        + "<h3>Watcher Log (latest 8 lines)</h3>"
        "<pre style='white-space:pre-wrap;overflow-wrap:anywhere;"
        "background:#020617;padding:10px;border-radius:8px;font-size:12px'>"
        + html.escape(log_text)
        + "</pre><small>Folder: "
        + html.escape(str(base))
        + "</small></section>"
    )


class Handler(BaseHTTPRequestHandler):

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/advanced-upload":
            _tm_handle_upload(self)
            return
        self.send_error(404, "Unknown POST route")

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        action = params.get("action", [""])[0]
        topic = params.get("topic", [""])[0].strip()
        message = ""

        if action == "input_start":
            project = params.get("project", [""])[0].strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,50}", project):
                message = "Invalid project ID."
            else:
                manifest = ROOT / "input_projects" / project / "manifest.json"
                if not manifest.is_file():
                    message = "Project manifest not found."
                else:
                    try:
                        import json as _tm_route_json
                        data = _tm_route_json.loads(
                            manifest.read_text(encoding="utf-8")
                        )
                        project_topic = str(data.get("topic", "")).strip()
                        if not project_topic:
                            message = "Project topic is empty."
                        elif any(job_is_running(n) for n, _ in video_jobs()):
                            message = "Another video job is running. Wait until it finishes."
                        else:
                            previous = os.environ.get("TM_INPUT_MANIFEST")
                            os.environ["TM_INPUT_MANIFEST"] = str(manifest.resolve())
                            try:
                                message = start_video_job(project, project_topic)
                            finally:
                                if previous is None:
                                    os.environ.pop("TM_INPUT_MANIFEST", None)
                                else:
                                    os.environ["TM_INPUT_MANIFEST"] = previous
                    except Exception as exc:
                        message = "Project start error: " + str(exc)
        elif action == "job_start":
            title = params.get("title", [""])[0].strip()
            message = start_video_job(title, topic)

        elif action == "job_save":
            title = params.get("title", [""])[0].strip()
            message = save_video(title)

        elif action == "ai_start":
            if not topic:
                message = "Please enter a topic first."
            else:
                message = start_script(
                    AI_SCRIPT, AI, "ai_shorts.log", topic
                )

        elif action == "ai_stop":
            message = stop_script(AI_SCRIPT)

        elif action == "watch_start":
            message = start_script(WATCH, VE, "video_watch.log")

        elif action == "watch_stop":
            message = stop_script(WATCH)

        elif action == "watch_status":
            message = "VideoEdit Watcher: " + (
                "Running" if running("auto_watch.py") else "Stopped"
            )

        elif action == "ev_start":
            if port_open(5000):
                message = "A service is already using port 5000."
            else:
                message = start_script(
                    EV_SCRIPT, EV, "evyapar.log"
                )

        elif action == "ev_stop":
            message = stop_script(EV_SCRIPT)

        elif action == "batch_start":
            if running("batch.sh"):
                message = "Batch पहले से चल रहा है।"
            else:
                with open(LOG / "batch_run.log", "a", encoding="utf-8") as lf:
                    lf.write("\n===== Batch started: " + time.ctime() + " =====\n")
                subprocess.Popen(
                    ["nohup", "bash", str(ROOT / "batch.sh")],
                    cwd=str(ROOT), stdin=subprocess.DEVNULL,
                    stdout=open(LOG / "batch_run.log", "a"), stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
                message = "Batch शुरू हो गया। नीचे progress देखें।"

        elif action == "batch_status":
            state = "चल रहा है" if running("batch.sh") else "रुका हुआ है"
            lines = (LOG / "pipeline.log").read_text(encoding="utf-8").splitlines()[-12:] if (LOG / "pipeline.log").exists() else []
            message = "Batch: " + state + "\n" + "\n".join(lines)

        elif action == "logs":
            self.send_logs()
            return

        body = page(message).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_logs(self):
        chunks = []
        for name in [
            "ai_shorts.log", "video_watch.log", "evyapar.log"
        ]:
            path = LOG / name
            chunks.append("\n\n===== " + name + " =====\n")
            if path.exists():
                try:
                    chunks.append(path.read_text(
                        encoding="utf-8", errors="replace"
                    )[-6000:])
                except OSError as e:
                    chunks.append(str(e))
            else:
                chunks.append("No log file yet.")

        content = html.escape("".join(chunks))
        body = f"""<!doctype html><html><head>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Termux Logs</title>
<style>body{{background:#0b1220;color:#eee;padding:15px;font-family:monospace}}
pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#152238;padding:12px;border-radius:9px}}
a{{color:#93c5fd}}</style></head><body>
<h2>Recent Logs</h2><pre>{content}</pre><a href="/">Back to Dashboard</a>
</body></html>""".encode("utf-8")

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


def menu():
    while True:
        print("""
================================
    TERMUX MASTER CONTROL
================================
1. System Status
2. Generate AI Short
3. Start VideoEdit Watcher
4. Stop VideoEdit Watcher
5. VideoEdit Process Status
6. Start E VYAPAR
7. Stop E VYAPAR
8. View Logs
9. Start Mobile Web Dashboard
0. Exit
""")
        choice = input("Select: ").strip()

        if choice == "0":
            print("Exited")
            break
        elif choice == "1":
            disk, ram = system_info()
            print("Storage:", disk)
            print("RAM:", ram)
            print("AI Shorts:", "Running" if running("ai_shorts_pro.py") else "Stopped")
            print("Watcher:", "Running" if running("auto_watch.py") else "Stopped")
            print("E-Vyapar:", "Running" if running("app.py") else "Stopped")
        elif choice == "2":
            topic = input("AI Shorts topic: ").strip()
            if topic:
                print(start_script(AI_SCRIPT, AI, "ai_shorts.log", topic))
        elif choice == "3":
            print(start_script(WATCH, VE, "video_watch.log"))
        elif choice == "4":
            print(stop_script(WATCH))
        elif choice == "5":
            print("Watcher:", "Running" if running("auto_watch.py") else "Stopped")
        elif choice == "6":
            print(start_script(EV_SCRIPT, EV, "evyapar.log"))
        elif choice == "7":
            print(stop_script(EV_SCRIPT))
        elif choice == "8":
            for p in LOG.glob("*.log"):
                print("\n====", p.name, "====")
                print(p.read_text(errors="replace")[-3000:])
        elif choice == "9":
            if port_open(PORT):
                print("Dashboard already running at http://127.0.0.1:8765")
            else:
                print("Dashboard starting...")
                try:
                    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
                except KeyboardInterrupt:
                    print("\nDashboard stopped.")
                except OSError as e:
                    print("Server error:", e)
        else:
            print("Invalid option.")


if __name__ == "__main__":
    menu()
