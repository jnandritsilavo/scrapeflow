# Changelog

## 1.0.0 - 2026-12-20

First release.

- Three kinds of jobs: `list` (records from listing pages, with pagination), `crawl` (follow links and keep the pages about a subject or the product pages) and `feed` (RSS and Atom, with feed discovery).
- Field types for text, numbers, prices written the English or the French way, dates, URLs and yes/no values; regular expressions; several values per field.
- Product data read from schema.org JSON-LD and Open Graph tags.
- Polite fetching: robots.txt always obeyed (also after redirects), Crawl-delay and Request-rate, a minimum delay per site, retries with backoff, Retry-After, size limits.
- SQLite history of every item and run, with new and changed items detected between runs.
- Outputs: HTML and Markdown reports, CSV, JSON, SQL scripts for SQLite, PostgreSQL and MySQL (with upserts) and a stand-alone SQLite file.
- Built-in scheduler with cron expressions, plus ready-made setups for cron, systemd and Windows Task Scheduler.
