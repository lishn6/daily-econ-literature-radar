# Default Configuration

Create `daily-econ-literature-radar.config.json` in the user's working directory. Keep real configs out of git.

The generated default config intentionally contains no personal research profile, target authors, email addresses, or passwords. It enables the economics Top 5 journals by default. After the user defines their research profile, recommend field-top journals from `field_journal_candidates` and let the user choose which to add.

Key fields:

- `research_profile`: `fields`, `jel_codes`, `keywords`, `methods`, `geographies`
- `target_journals`: exact journals to monitor through Crossref ISSN queries; Top 5 are enabled by default
- `target_authors`: author names and aliases to prioritize
- `nber`: NBER metadata settings, optional program/working-group filters, and `download_pdf: false`
- `rss_feeds`: CEPR, RePEc/NEP, Fed, journal, or other RSS/Atom feeds
- `source_caps`: soft caps that prevent one source type from crowding out the digest
- `email`: optional SMTP settings for email delivery

## Minimal Example

```json
{
  "timezone": "UTC",
  "push_time": "09:00",
  "language": "en",
  "max_papers": 10,
  "research_profile": {
    "fields": ["labor", "development"],
    "jel_codes": ["J01", "O10"],
    "keywords": ["employment", "migration"],
    "methods": ["difference-in-differences"],
    "geographies": []
  },
  "target_authors": [
    {
      "name": "Example Author",
      "aliases": ["E. Author"],
      "notes": "Optional tracking note"
    }
  ],
  "target_journals": [
    {
      "name": "American Economic Review",
      "tier": "top5",
      "field": "general",
      "issn": ["0002-8282"]
    }
  ],
  "nber": {
    "enabled": true,
    "metadata_base_url": "https://data.nber.org/nber_paper_chapter_metadata/tsv",
    "lookback_days": 14,
    "programs": [],
    "working_groups": [],
    "download_pdf": false
  },
  "rss_feeds": [
    {
      "name": "CEPR Discussion Papers",
      "source_kind": "working_papers",
      "url": "https://cepr.org/rss/discussion-paper"
    }
  ],
  "email": {
    "enabled": false,
    "provider": "gmail_smtp",
    "from": "",
    "to": "",
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "smtp_username": "",
    "smtp_password_env": "DAILY_RADAR_GMAIL_APP_PASSWORD",
    "smtp_password_file": ".secrets/gmail_app_password",
    "use_starttls": true
  }
}
```

## Privacy

Do not commit:

- `daily-econ-literature-radar.config.json`
- `.secrets/`
- `.env`
- `daily-econ-literature-radar-output/`
