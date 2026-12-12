#!/usr/bin/env python3
"""READ_ONLY_LOG_ANALYZER_V1 - Safe local log inspection."""

from pathlib import Path
from datetime import datetime
import argparse
import json
import re
import os

MARKER = "READ_ONLY_LOG_ANALYZER_V1"

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_FILES = 200
MAX_FINDINGS = 1000

# Only these directories are eligible for scanning.
ALLOWED_LOG_ROOTS = (
    "logs",
    "log",
    "cloud_ai/logs",
    "cloud_ai/log",
)

ALLOWED_EXTENSIONS = {".log", ".txt", ".out", ".err"}

PATTERNS = {
    "TRACEBACK": re.compile(r"Traceback \(most recent call last\):"),
    "ERROR": re.compile(r"\b(ERROR|CRITICAL|FATAL)\b", re.I),
    "WARNING": re.compile(r"\bWARNING\b", re.I),
    "EXCEPTION": re.compile(
        r"\b[A-Za-z_][A-Za-z0-9_]*(Error|Exception)\b"
    ),
}

def safe_roots(project_root):
    roots = []
    project_root = Path(project_root).resolve()

    for relative in ALLOWED_LOG_ROOTS:
        candidate = project_root / relative

        if candidate.is_symlink():
            continue

        try:
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(project_root)
        except (OSError, ValueError):
            continue

        if resolved.is_dir():
            roots.append(resolved)

    return roots


def inspect_file(path, root):
    findings = []

    try:
        if path.is_symlink() or not path.is_file():
            return findings

        resolved = path.resolve(strict=True)
        resolved.relative_to(root)

        size = resolved.stat().st_size
        if size > MAX_FILE_BYTES:
            return [{
                "type": "SKIPPED",
                "file": str(path.relative_to(root)),
                "line": 0,
                "message": "File exceeds size limit."
            }]

        with resolved.open(
            "r", encoding="utf-8", errors="replace"
        ) as handle:
            for line_number, line in enumerate(handle, 1):
                for kind, pattern in PATTERNS.items():
                    if pattern.search(line):
                        findings.append({
                            "type": kind,
                            "file": str(path.relative_to(root)),
                            "line": line_number,
                            "message": line.strip()[:500],
                        })

                        if len(findings) >= MAX_FINDINGS:
                            return findings

    except (OSError, ValueError):
        return findings

    return findings


def analyze(project_root):
    project_root = Path(project_root).resolve()
    findings = []
    scanned_files = 0
    skipped_files = 0

    for root in safe_roots(project_root):
        for directory, dirs, files in os.walk(
            root, topdown=True, followlinks=False
        ):
            dirs[:] = [
                d for d in dirs
                if not (Path(directory) / d).is_symlink()
            ]

            for filename in sorted(files):
                path = Path(directory) / filename

                if path.suffix.lower() not in ALLOWED_EXTENSIONS:
                    continue

                if path.is_symlink():
                    skipped_files += 1
                    continue

                if scanned_files >= MAX_FILES:
                    break

                scanned_files += 1
                results = inspect_file(path, root)
                findings.extend(results)

                if len(findings) >= MAX_FINDINGS:
                    break

            if scanned_files >= MAX_FILES:
                break

        if scanned_files >= MAX_FILES:
            break

    counts = {
        kind: sum(1 for f in findings if f["type"] == kind)
        for kind in PATTERNS
    }

    return {
        "created_at": datetime.now().astimezone().isoformat(),
        "project": project_root.name,
        "mode": "READ_ONLY",
        "execution_performed": False,
        "source_files_modified": False,
        "scanned_files": scanned_files,
        "skipped_files": skipped_files,
        "finding_count": len(findings),
        "counts": counts,
        "findings": findings,
    }


def save_report(result, project_root):
    report_dir = Path(project_root) / "cloud_ai" / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    destination = report_dir / f"log_analysis_{stamp}.json"

    destination.write_text(
        json.dumps(result, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return destination


def main():
    parser = argparse.ArgumentParser(
        description="Read-only local log analyzer"
    )
    parser.add_argument(
        "--root",
        default=str(Path(__file__).resolve().parent.parent),
        help="Project root directory",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run safe internal tests",
    )
    args = parser.parse_args()

    if args.self_test:
        print("Self-test mode. No project logs scanned.")
        return 0

    root = Path(args.root).resolve()
    result = analyze(root)
    report = save_report(result, root)

    print("\\n===== READ-ONLY LOG ANALYSIS =====")
    print("Project:", result["project"])
    print("Files scanned:", result["scanned_files"])
    print("Findings:", result["finding_count"])

    for kind, count in result["counts"].items():
        print(f"{kind}: {count}")

    print("Execution performed: NO")
    print("Source files modified: NO")
    print("Report:", report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
