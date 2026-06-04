# Source Notes

## Current Adapters

- Crossref target journals by ISSN.
- NBER official metadata TSV files.
- Generic RSS/Atom feeds, including CEPR and RePEc/NEP-style feeds.

## NBER

The NBER adapter uses official metadata files under:

```text
https://data.nber.org/nber_paper_chapter_metadata/tsv
```

It reads metadata such as paper number, title, authors, abstract, issue date, JEL codes, programs, projects, and DOI when available. It does not download PDFs. Keep `download_pdf` set to `false` unless the user explicitly requests a full-text workflow and access rules have been checked.

If `programs` and `working_groups` are empty, the adapter considers all recent NBER working papers and ranking handles relevance. Add filters when the user wants narrower monitoring.

## RSS

RSS/Atom feeds are useful for CEPR, RePEc/NEP, Federal Reserve working paper feeds, and journal alerts. Feeds vary in metadata quality. Treat RSS dates as publication/update dates from the feed, not necessarily formal publication dates.

## Crossref

Crossref is used for exact target journal monitoring by ISSN. Prefer official ISSNs from journal or Crossref/OpenAlex metadata. Do not invent ISSNs.

## Metadata Only

The skill works from open metadata: title, authors, source, date, abstract/description, DOI, URL, subjects, JEL codes, programs, and feed metadata. Do not infer paper findings when abstracts are absent.
