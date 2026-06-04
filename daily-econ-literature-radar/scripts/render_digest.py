#!/usr/bin/env python3
"""Render a fetched Daily Literature Radar JSON file as Markdown."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render literature radar JSON as Markdown.")
    parser.add_argument("data", help="Path to fetch JSON.")
    parser.add_argument("--output", help="Output Markdown path.")
    parser.add_argument("--date", help="Digest date label.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    data_path = Path(args.data)
    payload = json.loads(data_path.read_text(encoding="utf-8"))
    date_label = args.date or payload.get("generated_at_utc", "")[:10]
    output_path = Path(args.output) if args.output else data_path.parents[1] / f"{date_label}.md"

    papers = payload.get("papers", [])
    lines: list[str] = [
        f"# Daily Economics Literature Radar - {date_label}",
        "",
        f"Generated from `{data_path}`.",
        f"Found {payload.get('paper_count', 0)} papers from {payload.get('candidate_count', 0)} candidates since {payload.get('since_date', 'unknown')}.",
        "",
    ]

    source_mix = Counter(paper.get("source_kind", "unknown") for paper in papers)
    if source_mix:
        lines.extend(["## Source Mix", ""])
        for source, count in sorted(source_mix.items()):
            lines.append(f"- {source}: {count}")
        lines.append("")

    if papers:
        lines.extend(["## Top Picks", ""])
        for index, paper in enumerate(papers[:3], 1):
            lines.append(f"{index}. {paper.get('title', 'Untitled')}")
        lines.append("")

    for index, paper in enumerate(papers, 1):
        lines.extend(render_paper(index, paper))

    errors = payload.get("errors") or []
    if errors:
        lines.extend(["## Fetch Notes", ""])
        for error in errors:
            lines.append(f"- {error}")
        lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    print(output_path)


def render_paper(index: int, paper: dict[str, Any]) -> list[str]:
    authors = ", ".join(paper.get("authors") or []) or "Unknown"
    link = paper.get("url") or ""
    if not link and paper.get("doi"):
        link = f"https://doi.org/{paper['doi']}"
    matched = "; ".join(paper.get("matched_terms") or []) or "None"
    date = paper.get("date") or "Unknown"
    date_type = paper.get("date_type")
    date_text = f"{date} ({date_type})" if date_type else date

    lines = [
        f"### {index}. {paper.get('title', 'Untitled')}",
        "",
        f"- **Authors:** {authors}",
        f"- **Source:** {paper.get('source') or 'Unknown'}",
        f"- **Publication / update date:** {date_text}",
        f"- **DOI / URL:** {link or 'Unavailable'}",
        f"- **Matched keywords:** {matched}",
        f"- **Priority:** {paper.get('priority') or 'Unknown'}",
        "",
        "**Abstract:**",
        "",
        paper.get("abstract") or "No abstract available from source metadata.",
    ]

    notes = paper.get("notes") or []
    if notes:
        lines.extend(["", "**Note:**", ""])
        lines.extend(f"- {note}" for note in notes)
    lines.append("")
    return lines


if __name__ == "__main__":
    main()
