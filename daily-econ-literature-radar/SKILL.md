---
name: daily-econ-literature-radar
description: Track economics papers from working paper series, RSS feeds, target journals, and target authors; rank them against a user-provided research profile; render a Markdown digest; and optionally send the digest by email. Use when the user asks for economics literature alerts, paper radar, NBER/CEPR/RePEc monitoring, target journal monitoring, target author tracking, or daily literature email digests.
metadata:
  short-description: Economics paper radar
---

# Daily Literature Radar

Use this skill to configure and run an economics literature radar. It fetches open metadata from working paper sources, RSS feeds, and target journals, ranks candidates against the user's settings, and renders a concise daily digest.

## Setup Requirements

Before the first real run, customize:

- research profile: fields, JEL codes, keywords, methods, geographies
- target journals: Top 5 journals are enabled by default; after the research profile is set, recommend field-top journals and let the user choose which to add
- target authors: names and aliases
- working paper source filters: NBER programs/working groups, RSS feeds
- output limit and source caps
- email settings only if the user wants daily email delivery

Do not invent journal ISSNs, author aliases, or source endpoints. If uncertain, ask the user or verify from official metadata.

## Standard Markdown Workflow

1. Create a local config from the example:

```bash
python3 daily-econ-literature-radar/scripts/economics_literature_radar.py init-config --config daily-econ-literature-radar.config.json
```

2. Edit `daily-econ-literature-radar.config.json`.
3. Fetch candidates:

```bash
python3 daily-econ-literature-radar/scripts/economics_literature_radar.py fetch --config daily-econ-literature-radar.config.json
```

4. Render Markdown:

```bash
python3 daily-econ-literature-radar/scripts/render_digest.py PATH_TO_FETCH_JSON --output daily-econ-literature-radar-output/YYYY-MM-DD.md
```

5. After the user confirms the digest should count as processed, mark success:

```bash
python3 daily-econ-literature-radar/scripts/economics_literature_radar.py mark-success --config daily-econ-literature-radar.config.json --data PATH_TO_FETCH_JSON
```

## Fixed-Time Daily Email Workflow

If email is enabled and configured, run the full pipeline from a scheduler such as Codex automation, cron, macOS LaunchAgent, or Windows Task Scheduler:

```bash
python3 daily-econ-literature-radar/scripts/run_daily_radar.py --config daily-econ-literature-radar.config.json
```

This fetches, renders, sends an HTML email with Markdown fallback, and marks success only after email sending succeeds. The script performs one run; fixed-time daily delivery comes from the scheduler invoking it at the configured time.

Keep app passwords and SMTP secrets in environment variables or ignored secret files. Never print, quote, summarize, or commit secrets.

## Output Format

Each paper should include:

- title
- authors
- source
- publication/update date and date type
- DOI or URL
- matched keywords/topics/authors
- priority
- original source-provided abstract, if available
- notes for title-only records, duplicates, or source caveats

Do not download paywalled or restricted PDFs. Do not infer findings from title-only metadata.

## References

- Read `references/default-config.md` when creating or explaining configuration.
- Read `references/source-notes.md` before changing source behavior.
- Read `references/journal-watchlist.md` when helping users choose target journals.
