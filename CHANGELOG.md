# Changelog

## 1.1.0 - 2026-12-22

- New `scrapeflow web` command: a web app to create, test and run jobs, browse and search the records, see the changes
  between runs, open and download the reports and exports, start the built-in scheduler and change the settings,
  in English or French. It only uses the Python standard library and listens on this computer by default
  (other addresses need an access token).
- Project files may have no jobs yet (the web app starts from an empty or a sample project).
- Docker Compose: an optional `web` service.

## 1.0.0 - 2026-12-20

First release.

- Three kinds of jobs: `list` (records from listing pages, with pagination), `crawl` (follow links and keep the pages about a subject or the product pages) and `feed` (RSS and Atom, with feed discovery).
- Field types for text, numbers, prices written the English or the French way, dates, URLs and yes/no values; regular expressions; several values per field.
- Product data read from schema.org JSON-LD and Open Graph tags.
- Polite fetching: robots.txt always obeyed (also after redirects), Crawl-delay and Request-rate, a minimum delay per site, retries with backoff, Retry-After, size limits.
- SQLite history of every item and run, with new and changed items detected between runs.
- Outputs: HTML and Markdown reports, CSV, JSON, SQL scripts for SQLite, PostgreSQL and MySQL (with upserts) and a stand-alone SQLite file.
- Built-in scheduler with cron expressions, plus ready-made setups for cron, systemd and Windows Task Scheduler.
