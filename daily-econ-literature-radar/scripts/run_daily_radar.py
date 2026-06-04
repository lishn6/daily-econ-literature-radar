#!/usr/bin/env python3
"""Run the full Daily Literature Radar pipeline."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run fetch, render, send, and mark-success.")
    parser.add_argument("--config", default="daily-econ-literature-radar.config.json", help="Config JSON path.")
    parser.add_argument("--skip-send", action="store_true", help="Render digest but do not send email.")
    parser.add_argument("--skip-mark-success", action="store_true", help="Do not update seen state.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    script_dir = Path(__file__).resolve().parent
    project_root = script_dir.parents[1]
    config_path = (project_root / args.config).resolve()

    if not config_path.exists():
        raise SystemExit(f"Missing config: {config_path}")

    fetch_result = run_command(
        [
            sys.executable,
            str(script_dir / "economics_literature_radar.py"),
            "fetch",
            "--config",
            str(config_path),
        ],
        cwd=project_root,
    )
    data_path = (project_root / fetch_result.stdout.strip().splitlines()[-1]).resolve()
    if not data_path.exists():
        raise SystemExit(f"Fetch did not produce data JSON: {data_path}")

    payload = json.loads(data_path.read_text(encoding="utf-8"))
    date_label = payload.get("generated_at_utc", "")[:10] or data_path.stem[:10]
    digest_path = project_root / "daily-econ-literature-radar-output" / f"{date_label}.md"

    run_command(
        [
            sys.executable,
            str(script_dir / "render_digest.py"),
            str(data_path),
            "--output",
            str(digest_path),
            "--date",
            date_label,
        ],
        cwd=project_root,
    )

    sent = False
    if not args.skip_send:
        subject = f"Daily Economics Literature Radar - {date_label}"
        run_command(
            [
                sys.executable,
                str(script_dir / "send_digest.py"),
                str(digest_path),
                "--config",
                str(config_path),
                "--subject",
                subject,
            ],
            cwd=project_root,
        )
        sent = True

    if sent and not args.skip_mark_success:
        run_command(
            [
                sys.executable,
                str(script_dir / "economics_literature_radar.py"),
                "mark-success",
                "--config",
                str(config_path),
                "--data",
                str(data_path),
            ],
            cwd=project_root,
        )

    print(f"data={data_path}")
    print(f"digest={digest_path}")
    print(f"papers={payload.get('paper_count', 0)}")
    print(f"candidates={payload.get('candidate_count', 0)}")
    print(f"errors={len(payload.get('errors') or [])}")
    print(f"sent={sent}")
    print(f"marked_success={sent and not args.skip_mark_success}")


def run_command(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, cwd=cwd, text=True, capture_output=True, check=False)
    if result.returncode != 0:
        if result.stdout:
            print(result.stdout, file=sys.stderr)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        raise SystemExit(result.returncode)
    return result


if __name__ == "__main__":
    main()
