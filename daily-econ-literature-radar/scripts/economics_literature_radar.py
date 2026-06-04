#!/usr/bin/env python3
"""Fetch and rank economics literature candidates for Daily Literature Radar.

This script intentionally stops at metadata collection and ranking. Codex reads
the output JSON and builds the digest, using source-provided abstracts directly.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import email.utils
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


DEFAULT_CONFIG_NAME = "daily-econ-literature-radar.config.json"
DEFAULT_OUTPUT_DIR = "daily-econ-literature-radar-output"
USER_AGENT = "daily-econ-literature-radar/0.1 (mailto:configure-in-config@example.com)"


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Economics literature radar")
    parser.add_argument(
        "command",
        choices=["fetch", "mark-success", "init-config"],
        help="Action to run.",
    )
    parser.add_argument("--config", default=DEFAULT_CONFIG_NAME, help="Config JSON path.")
    parser.add_argument("--data", help="Fetch JSON path for mark-success.")
    return parser.parse_args()


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")


def default_config() -> dict[str, Any]:
    return {
        "timezone": "UTC",
        "push_time": "09:00",
        "language": "en",
        "recipient_email": "",
        "email": {
            "enabled": False,
            "provider": "gmail_smtp",
            "from": "",
            "to": "",
            "smtp_host": "smtp.gmail.com",
            "smtp_port": 587,
            "smtp_username": "",
            "smtp_password_env": "DAILY_RADAR_GMAIL_APP_PASSWORD",
            "smtp_password_file": ".secrets/gmail_app_password",
            "use_starttls": True,
        },
        "output_dir": DEFAULT_OUTPUT_DIR,
        "lookback_days_first_run": 7,
        "max_papers": 10,
        "per_source_rows": 25,
        "first_time_customization": {
            "required": True,
            "confirm_before_automation": [
                "research_profile",
                "target_journals",
                "target_authors",
                "working_paper_feeds",
                "recipient_email",
                "push_time",
                "timezone",
            ],
            "notes": "Customize the user's research topics and target journal list before scheduling recurring runs.",
        },
        "research_profile": {
            "fields": [],
            "jel_codes": [],
            "keywords": [],
            "methods": [],
            "geographies": [],
        },
        "target_authors": [],
        "source_caps": {"target_journals": 5, "working_papers": 6, "nber": 6, "rss": 5},
        "nber": {
            "enabled": True,
            "metadata_base_url": "https://data.nber.org/nber_paper_chapter_metadata/tsv",
            "lookback_days": 14,
            "programs": [],
            "working_groups": [],
            "download_pdf": False,
        },
        "target_journals": [
            {"name": "American Economic Review", "tier": "top5", "field": "general", "issn": ["0002-8282"]},
            {"name": "Econometrica", "tier": "top5", "field": "general", "issn": ["0012-9682", "1468-0262"]},
            {"name": "Journal of Political Economy", "tier": "top5", "field": "general", "issn": ["0022-3808", "1537-534X"]},
            {"name": "Quarterly Journal of Economics", "tier": "top5", "field": "general", "issn": ["0033-5533", "1531-4650"]},
            {"name": "Review of Economic Studies", "tier": "top5", "field": "general", "issn": ["0034-6527", "1467-937X"]},
        ],
        "field_journal_candidates": [
            "Journal of Labor Economics",
            "Journal of Human Resources",
            "Labour Economics",
            "American Economic Journal: Applied Economics",
            "Journal of Development Economics",
            "Journal of Public Economics",
            "Economics of Education Review",
            "Economic Development and Cultural Change",
            "Demography",
            "Population and Development Review",
            "Journal of Health Economics",
            "Journal of Urban Economics",
            "American Economic Journal: Economic Policy",
            "Journal of Population Economics",
            "World Development",
            "Journal of Comparative Economics",
        ],
        "rss_feeds": [
            {
                "name": "CEPR Discussion Papers",
                "source_kind": "working_papers",
                "url": "https://cepr.org/rss/discussion-paper",
            }
        ],
        "manual_sources": [
            {
                "name": "NBER Working Papers",
                "source_kind": "working_papers",
                "url": "https://www.nber.org/papers",
                "note": "Priority source fetched from official metadata. PDF downloads are disabled.",
            }
        ],
    }


def init_config(config_path: Path) -> None:
    if config_path.exists():
        print(f"Config already exists: {config_path}", file=sys.stderr)
        return
    write_json(config_path, default_config())
    print(str(config_path))


def strip_markup(value: str | None) -> str:
    if not value:
        return ""
    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def normalize_date(value: Any) -> str:
    if not value:
        return ""
    if isinstance(value, str):
        return value[:10]
    if isinstance(value, dict):
        parts = value.get("date-parts") or []
        if parts and parts[0]:
            nums = list(parts[0])
            while len(nums) < 3:
                nums.append(1)
            try:
                return dt.date(int(nums[0]), int(nums[1]), int(nums[2])).isoformat()
            except ValueError:
                return ""
    return ""


def parse_rss_date(value: str | None) -> str:
    if not value:
        return ""
    try:
        parsed = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return value[:10]
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc).date().isoformat()


def http_get(url: str, accept: str = "application/json") -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": accept,
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def crossref_url(issn: str, since: dt.date, rows: int) -> str:
    params = {
        "filter": f"issn:{issn},from-pub-date:{since.isoformat()},type:journal-article",
        "sort": "published",
        "order": "desc",
        "rows": str(rows),
        "select": "DOI,title,author,published-print,published-online,published,created,container-title,abstract,subject,URL,ISSN",
    }
    return "https://api.crossref.org/works?" + urllib.parse.urlencode(params)


def fetch_crossref_journal(journal: dict[str, Any], since: dt.date, rows: int) -> tuple[list[dict[str, Any]], list[str]]:
    papers: list[dict[str, Any]] = []
    errors: list[str] = []
    for issn in journal.get("issn", []):
        url = crossref_url(str(issn), since, rows)
        try:
            payload = json.loads(http_get(url).decode("utf-8"))
        except (urllib.error.URLError, json.JSONDecodeError, TimeoutError) as exc:
            errors.append(f"Crossref {journal.get('name')} {issn}: {exc}")
            continue
        for item in payload.get("message", {}).get("items", []):
            title = first(item.get("title"))
            doi = item.get("DOI") or ""
            authors = format_crossref_authors(item.get("author") or [])
            source = first(item.get("container-title")) or journal.get("name", "")
            date, date_type = crossref_date(item)
            paper = {
                "id": stable_id("doi", doi) if doi else stable_id("crossref", f"{source}|{title}|{date}"),
                "title": title,
                "authors": authors,
                "source": source,
                "source_kind": "target_journals",
                "source_tier": journal.get("tier", ""),
                "field": journal.get("field", ""),
                "date": date,
                "date_type": date_type,
                "doi": doi,
                "url": doi_url(doi) or item.get("URL", ""),
                "abstract": strip_markup(item.get("abstract")),
                "keywords": listify(item.get("subject")),
                "raw_source": "crossref",
                "notes": [],
            }
            papers.append(paper)
    return papers, errors


def first(values: Any) -> str:
    if isinstance(values, list) and values:
        return str(values[0])
    if isinstance(values, str):
        return values
    return ""


def crossref_date(item: dict[str, Any]) -> tuple[str, str]:
    candidates = [
        ("publication date (online)", item.get("published-online")),
        ("publication date (print)", item.get("published-print")),
        ("publication date", item.get("published")),
        ("metadata created date", item.get("created")),
    ]
    for label, value in candidates:
        date = normalize_date(value)
        if date:
            return date, label
    return "", ""


def listify(values: Any) -> list[str]:
    if values is None:
        return []
    if isinstance(values, list):
        return [str(v) for v in values if v]
    return [str(values)]


def format_crossref_authors(authors: list[dict[str, Any]]) -> list[str]:
    formatted: list[str] = []
    for author in authors:
        given = author.get("given", "")
        family = author.get("family", "")
        name = " ".join(part for part in [given, family] if part).strip()
        if name:
            formatted.append(name)
    return formatted


def doi_url(doi: str) -> str:
    if not doi:
        return ""
    return "https://doi.org/" + doi


def stable_id(prefix: str, value: str) -> str:
    normalized = re.sub(r"\s+", " ", value or "").strip().lower()
    return f"{prefix}:{normalized}"


def child_text(item: ET.Element, tag_suffix: str) -> str:
    for child in item:
        if child.tag.lower().endswith(tag_suffix.lower()):
            return child.text or ""
    return ""


def rss_date_value(item: ET.Element) -> tuple[str, str]:
    candidates = [
        ("RSS publication date", child_text(item, "pubDate")),
        ("feed publication date", child_text(item, "published")),
        ("feed updated date", child_text(item, "updated")),
    ]
    for label, value in candidates:
        if value:
            return value, label
    return "", ""


def fetch_rss_feed(feed: dict[str, Any], since: dt.date, rows: int) -> tuple[list[dict[str, Any]], list[str]]:
    url = feed.get("url", "")
    if not url:
        return [], [f"RSS {feed.get('name', '<unnamed>')}: missing url"]
    try:
        raw = http_get(url, accept="application/rss+xml, application/atom+xml, text/xml")
        root = ET.fromstring(raw)
    except (urllib.error.URLError, ET.ParseError, TimeoutError) as exc:
        return [], [f"RSS {feed.get('name')} {url}: {exc}"]

    items = root.findall(".//item")
    if not items:
        items = root.findall(".//{http://www.w3.org/2005/Atom}entry")

    papers: list[dict[str, Any]] = []
    for item in items[: rows * 2]:
        title = strip_markup(child_text(item, "title"))
        link = child_text(item, "link")
        if not link:
            for child in item:
                if child.tag.endswith("link"):
                    link = child.attrib.get("href", "")
                    break
        published, date_type = rss_date_value(item)
        date = parse_rss_date(published)
        if date and date < since.isoformat():
            continue
        description = (
            child_text(item, "description")
            or child_text(item, "summary")
            or child_text(item, "content")
        )
        authors = extract_rss_authors(item)
        paper = {
            "id": stable_id("url", link or f"{feed.get('name')}|{title}|{date}"),
            "title": title,
            "authors": authors,
            "source": feed.get("name", "RSS feed"),
            "source_kind": feed.get("source_kind", "rss"),
            "source_tier": feed.get("tier", ""),
            "field": feed.get("field", ""),
            "date": date,
            "date_type": date_type,
            "doi": extract_doi(link + " " + description),
            "url": link,
            "abstract": strip_markup(description),
            "keywords": listify(feed.get("keywords", [])),
            "raw_source": "rss",
            "notes": [],
        }
        papers.append(paper)
        if len(papers) >= rows:
            break
    return papers, []


def fetch_nber(config: dict[str, Any], since: dt.date) -> tuple[list[dict[str, Any]], list[str]]:
    nber = config.get("nber", {})
    if not nber.get("enabled"):
        return [], []
    if nber.get("download_pdf"):
        return [], ["NBER PDF downloads are disabled by policy; set download_pdf to false."]

    base_url = str(nber.get("metadata_base_url", "")).rstrip("/")
    if not base_url:
        return [], ["NBER: missing metadata_base_url"]

    nber_since = since
    if nber.get("lookback_days"):
        nber_since = max(since, (utc_now() - dt.timedelta(days=int(nber["lookback_days"]))).date())

    errors: list[str] = []
    try:
        refs = read_nber_tsv(base_url, "ref.tsv")
        abstracts = rows_by_paper(read_nber_tsv(base_url, "abs.tsv"), "abstract")
        authors = rows_by_paper(read_nber_tsv(base_url, "auths.tsv"), "name")
        programs = rows_by_paper(read_nber_tsv(base_url, "prog.tsv"), "program")
        projects = rows_by_paper(read_nber_project_tsv(base_url), "project")
        jels = rows_by_paper(read_nber_tsv(base_url, "jel.tsv"), "jel")
    except (urllib.error.URLError, TimeoutError, csv.Error, UnicodeDecodeError) as exc:
        return [], [f"NBER metadata: {exc}"]

    allowed_programs = {str(v).lower() for v in listify(nber.get("programs"))}
    allowed_projects = {str(v).lower() for v in listify(nber.get("working_groups"))}
    papers: list[dict[str, Any]] = []
    for row in refs:
        paper_number = (row.get("paper") or "").strip()
        if not paper_number:
            continue
        issue_date = normalize_nber_date(row.get("issue_date", ""))
        if issue_date and issue_date < nber_since.isoformat():
            continue

        paper_programs = programs.get(paper_number, [])
        paper_projects = projects.get(paper_number, [])
        if allowed_programs or allowed_projects:
            program_match = any(p.lower() in allowed_programs for p in paper_programs)
            project_match = any(p.lower() in allowed_projects for p in paper_projects)
            if not program_match and not project_match:
                continue

        title = strip_markup(row.get("title", ""))
        doi = row.get("doi", "").strip()
        paper = {
            "id": stable_id("nber", paper_number),
            "title": title,
            "authors": authors.get(paper_number) or split_authors(row.get("author", "")),
            "source": "NBER Working Papers",
            "source_kind": "nber",
            "source_tier": "working_paper_series",
            "field": " / ".join(paper_programs + paper_projects),
            "date": issue_date,
            "date_type": "NBER issue date",
            "doi": doi,
            "url": f"https://www.nber.org/papers/{paper_number}",
            "abstract": strip_markup(first(abstracts.get(paper_number))),
            "keywords": sorted(set(paper_programs + paper_projects + jels.get(paper_number, []))),
            "raw_source": "nber_metadata",
            "notes": ["NBER metadata only; PDF was not downloaded."],
        }
        papers.append(paper)
    return papers, errors


def read_nber_tsv(base_url: str, filename: str) -> list[dict[str, str]]:
    raw = http_get(f"{base_url}/{filename}", accept="text/tab-separated-values, text/plain")
    text = raw.decode("utf-8-sig")
    return list(csv.DictReader(text.splitlines(), delimiter="\t"))


def read_nber_project_tsv(base_url: str) -> list[dict[str, str]]:
    try:
        return read_nber_tsv(base_url, "project.tsv")
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
    return read_nber_tsv(base_url, "proj.tsv")


def rows_by_paper(rows: list[dict[str, str]], value_field: str) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {}
    for row in rows:
        paper = (row.get("paper") or "").strip()
        value = strip_markup(row.get(value_field, ""))
        if paper and value:
            grouped.setdefault(paper, []).append(value)
    return grouped


def normalize_nber_date(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    for fmt in ["%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%B %Y", "%b %Y", "%Y"]:
        try:
            parsed = dt.datetime.strptime(value, fmt)
            return parsed.date().isoformat()
        except ValueError:
            continue
    return value[:10]


def split_authors(value: str) -> list[str]:
    clean = strip_markup(value)
    if not clean:
        return []
    parts = re.split(r"\s+and\s+|;\s*", clean)
    if len(parts) == 1:
        parts = [part.strip() for part in clean.split(",") if part.strip()]
    return [part.strip() for part in parts if part.strip()]


def extract_rss_authors(item: ET.Element) -> list[str]:
    authors: list[str] = []
    for child in item.iter():
        tag = child.tag.lower()
        if tag.endswith("creator") or tag.endswith("author") or tag.endswith("name"):
            text = strip_markup(child.text)
            if text and text not in authors:
                authors.append(text)
    return authors


def extract_doi(text: str) -> str:
    match = re.search(r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+\b", text or "", flags=re.I)
    return match.group(0) if match else ""


def get_since(config: dict[str, Any], state: dict[str, Any]) -> dt.date:
    if state.get("last_success_utc"):
        try:
            return dt.datetime.fromisoformat(state["last_success_utc"]).date()
        except ValueError:
            pass
    lookback = int(config.get("lookback_days_first_run", 7))
    return (utc_now() - dt.timedelta(days=lookback)).date()


def fetch_all(config: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    since = get_since(config, state)
    rows = int(config.get("per_source_rows", 25))
    all_papers: list[dict[str, Any]] = []
    errors: list[str] = []

    for journal in config.get("target_journals", []):
        papers, source_errors = fetch_crossref_journal(journal, since, rows)
        all_papers.extend(papers)
        errors.extend(source_errors)
        time.sleep(0.2)

    papers, source_errors = fetch_nber(config, since)
    all_papers.extend(papers)
    errors.extend(source_errors)
    time.sleep(0.2)

    for feed in config.get("rss_feeds", []):
        papers, source_errors = fetch_rss_feed(feed, since, rows)
        all_papers.extend(papers)
        errors.extend(source_errors)
        time.sleep(0.2)

    seen_ids = set(state.get("seen_ids", []))
    deduped = dedupe(all_papers)
    fresh = [paper for paper in deduped if paper["id"] not in seen_ids]
    ranked = rank_papers(fresh, config)
    capped = apply_caps(ranked, config)
    limited = capped[: int(config.get("max_papers", 10))]

    return {
        "generated_at_utc": utc_now().isoformat(),
        "since_date": since.isoformat(),
        "max_papers": int(config.get("max_papers", 10)),
        "paper_count": len(limited),
        "candidate_count": len(all_papers),
        "fresh_count": len(fresh),
        "papers": limited,
        "errors": errors,
        "manual_sources": config.get("manual_sources", []),
    }


def dedupe(papers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_key: dict[str, dict[str, Any]] = {}
    for paper in papers:
        key = dedupe_key(paper)
        existing = by_key.get(key)
        if not existing:
            by_key[key] = paper
            continue
        by_key[key] = merge_papers(existing, paper)
    return list(by_key.values())


def dedupe_key(paper: dict[str, Any]) -> str:
    if paper.get("doi"):
        return stable_id("doi", paper["doi"])
    title = re.sub(r"[^a-z0-9 ]", "", (paper.get("title") or "").lower())
    title = re.sub(r"\s+", " ", title).strip()
    first_author = (paper.get("authors") or [""])[0].lower() if paper.get("authors") else ""
    return stable_id("title", f"{title}|{first_author}")


def merge_papers(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    merged = dict(left)
    for field in ["abstract", "doi", "url", "date"]:
        if not merged.get(field) and right.get(field):
            merged[field] = right[field]
    merged["keywords"] = sorted(set(listify(left.get("keywords")) + listify(right.get("keywords"))))
    sources = sorted(set([left.get("source", ""), right.get("source", "")]) - {""})
    if len(sources) > 1:
        merged["source"] = " / ".join(sources)
        merged.setdefault("notes", []).append("Possible duplicate or multi-source record.")
    return merged


def rank_papers(papers: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    profile = config.get("research_profile", {})
    terms = profile_terms(profile)
    target_authors = target_author_terms(config)
    ranked: list[dict[str, Any]] = []
    for paper in papers:
        score = 0
        matched_terms: list[str] = []
        source_kind = paper.get("source_kind", "")
        source = (paper.get("source") or "").lower()
        haystack_title = f"{paper.get('title', '')}".lower()
        haystack_body = f"{paper.get('abstract', '')} {' '.join(listify(paper.get('keywords')))} {paper.get('field', '')}".lower()

        if source_kind == "target_journals":
            score += 40
        if source_kind in ["working_papers", "nber"]:
            score += 30
        if paper.get("source_tier") == "top5":
            score += 25
        if any(name in source for name in ["nber", "cepr", "repec", "nep", "iza"]):
            score += 15

        for term in terms:
            term_l = term.lower()
            if term_l in haystack_title:
                score += 12
                matched_terms.append(term)
            elif term_l in haystack_body:
                score += 5
                matched_terms.append(term)

        authors_lower = " | ".join(paper.get("authors") or []).lower()
        matched_authors = [
            display
            for display, aliases in target_authors
            if any(alias and alias in authors_lower for alias in aliases)
        ]
        if matched_authors:
            score += 35
            for author in matched_authors:
                matched_terms.append(f"target author: {author}")

        if not paper.get("abstract"):
            score -= 10
            paper.setdefault("notes", []).append("Title-only or no abstract available.")

        paper["score"] = score
        paper["matched_terms"] = sorted(set(matched_terms))
        paper["priority"] = priority_from_score(score)
        ranked.append(paper)

    return sorted(ranked, key=lambda p: (p.get("score", 0), p.get("date", "")), reverse=True)


def profile_terms(profile: dict[str, Any]) -> list[str]:
    values: list[str] = []
    for key in ["fields", "jel_codes", "keywords", "methods", "geographies"]:
        values.extend(listify(profile.get(key)))
    return [v for v in values if v]


def target_author_terms(config: dict[str, Any]) -> list[tuple[str, list[str]]]:
    authors: list[tuple[str, list[str]]] = []
    for entry in config.get("target_authors", []):
        if isinstance(entry, str):
            name = entry.strip()
            aliases = [name]
        elif isinstance(entry, dict):
            name = str(entry.get("name", "")).strip()
            aliases = [name] + [str(alias).strip() for alias in listify(entry.get("aliases"))]
        else:
            continue
        aliases = [alias.lower() for alias in aliases if alias]
        if name and aliases:
            authors.append((name, aliases))

    legacy_profile = config.get("research_profile", {})
    for name in listify(legacy_profile.get("author_watchlist")):
        clean = name.strip()
        if clean:
            authors.append((clean, [clean.lower()]))
    return authors


def priority_from_score(score: int) -> str:
    if score >= 65:
        return "High"
    if score >= 35:
        return "Medium"
    return "Low"


def apply_caps(papers: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    caps = config.get("source_caps", {})
    counts: dict[str, int] = {}
    selected: list[dict[str, Any]] = []
    overflow: list[dict[str, Any]] = []
    for paper in papers:
        kind = paper.get("source_kind", "rss")
        cap = caps.get(kind)
        if cap is None:
            selected.append(paper)
            continue
        if counts.get(kind, 0) < int(cap):
            selected.append(paper)
            counts[kind] = counts.get(kind, 0) + 1
        else:
            overflow.append(paper)
    max_papers = int(config.get("max_papers", 10))
    return (selected + overflow)[:max_papers]


def fetch_command(config_path: Path) -> None:
    config = load_json(config_path, None)
    if not config:
        raise SystemExit(f"Missing config. Run init-config first: {config_path}")
    output_dir = Path(config.get("output_dir", DEFAULT_OUTPUT_DIR))
    state_path = output_dir / "state.json"
    state = load_json(state_path, {"seen_ids": [], "last_success_utc": ""})
    payload = fetch_all(config, state)
    stamp = utc_now().strftime("%Y-%m-%dT%H%M%SZ")
    data_path = output_dir / "data" / f"{stamp}.json"
    write_json(data_path, payload)
    print(str(data_path))


def mark_success(config_path: Path, data_path: Path | None) -> None:
    config = load_json(config_path, None)
    if not config:
        raise SystemExit(f"Missing config: {config_path}")
    if not data_path:
        raise SystemExit("--data is required for mark-success")
    payload = load_json(data_path, None)
    if not payload:
        raise SystemExit(f"Missing data: {data_path}")
    output_dir = Path(config.get("output_dir", DEFAULT_OUTPUT_DIR))
    state_path = output_dir / "state.json"
    state = load_json(state_path, {"seen_ids": [], "last_success_utc": ""})
    seen = set(state.get("seen_ids", []))
    for paper in payload.get("papers", []):
        if paper.get("id"):
            seen.add(paper["id"])
    state["seen_ids"] = sorted(seen)
    state["last_success_utc"] = utc_now().isoformat()
    write_json(state_path, state)
    print(str(state_path))


def main() -> None:
    args = parse_args()
    config_path = Path(args.config)
    if args.command == "init-config":
        init_config(config_path)
    elif args.command == "fetch":
        fetch_command(config_path)
    elif args.command == "mark-success":
        mark_success(config_path, Path(args.data) if args.data else None)


if __name__ == "__main__":
    main()
