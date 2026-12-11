import os
import sys
import time
import signal
import socket
import subprocess
import urllib.parse
import html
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


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        action = params.get("action", [""])[0]
        topic = params.get("topic", [""])[0].strip()
        message = ""

        if action == "ai_start":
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
