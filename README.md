# scrapeflow

[![Tests](https://github.com/jnandritsilavo/scrapeflow/actions/workflows/tests.yml/badge.svg)](https://github.com/jnandritsilavo/scrapeflow/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

Polite, configurable web scraping on any subject. Describe what to collect in a small YAML file,
and scrapeflow downloads the pages, extracts the records, remembers what changed since the last run,
and writes an **HTML or Markdown report**, **CSV/JSON files** or **SQL** for SQLite, PostgreSQL or MySQL.
A **built-in scheduler** runs each job at its own time, or you can hand the jobs to cron, systemd
or Windows Task Scheduler.

```text
$ scrapeflow run examples/books.yml
books: ok - 31 item(s), 2 new, 3 changed, 5 page(s), 0 error(s)
  output/books/books-20261220-070002.html
  output/books/books-20261220-070002.csv
  output/books/books-20261220-070002.sql
  output/books/books.sqlite
```

## Features

- **Three kinds of jobs**
  - `list`: one record per repeated block of a page (products, offers, articles, job ads...), following "next page" links.
  - `crawl`: follow links from start pages and keep the pages that mention your keywords, or only the product pages.
  - `feed`: read RSS and Atom feeds (or find the feed a page advertises) and keep the entries about your subjects.
- **CSS selectors** with typed fields: text, HTML, integers, numbers, prices written the English or the French way
  (`£51.77`, `1 250 000 Ar`, `1.234,56 €`), dates, absolute URLs, yes/no values, regular expressions and multi-value fields.
- **Product data without selectors**: name, SKU, brand, price, currency, availability and rating are read from the
  schema.org JSON-LD or Open Graph tags that most online shops publish.
- **Change tracking**: every item is stored in SQLite with its first and last sighting; each run lists the new items and
  the fields that changed (a price drop, a new stock status...).
- **Reports and exports**: self-contained HTML report (light and dark mode), Markdown, CSV that opens cleanly in Excel,
  JSON, SQL scripts with `CREATE TABLE` and upserts for SQLite, PostgreSQL and MySQL, and a stand-alone SQLite file.
- **Scheduling**: cron expressions per job, a built-in scheduler that never runs two copies at once, and ready-made
  setups for cron, systemd, Windows Task Scheduler and Docker.
- **A web app** (`scrapeflow web`): create and edit jobs with a form, test the selectors on a live page, run jobs,
  browse and search the records, see what changed, open the reports and download the files, and start the scheduler,
  all from the browser, in English or French. It needs nothing more than scrapeflow itself.
- **A good citizen by design** (see [below](#being-a-good-citizen)): robots.txt is always obeyed, requests to a site
  are spaced, `429 Too Many Requests` slows the tool down, and the user agent says who you are.

## Install

Python 3.9 or newer.

```bash
pip install git+https://github.com/jnandritsilavo/scrapeflow.git
```

or from a copy of the repository:

```bash
git clone https://github.com/jnandritsilavo/scrapeflow.git
cd scrapeflow
python -m pip install .
```

This installs the `scrapeflow` command (`python -m scrapeflow` works too).

## Quick start

```bash
scrapeflow init scrapeflow.yml          # a commented sample project with three jobs
scrapeflow validate scrapeflow.yml      # check the file
scrapeflow preview scrapeflow.yml --job books   # try the selectors on one page, nothing is saved
scrapeflow run scrapeflow.yml           # run every job now and write the outputs
scrapeflow schedule scrapeflow.yml      # keep running, each job at its scheduled time
```

Prefer a browser? `scrapeflow web` does all of this from a page; see [The web app](#the-web-app).

Reports and exports go to `output/<job>/`: one file per run (`books-20261220-070002.html`) plus a copy named
`books-latest.html` that always shows the last run. Paths in the project file are relative to the file itself.

## The web app

```bash
scrapeflow web                     # uses scrapeflow.yml, created with three sample jobs if it does not exist
scrapeflow web project.yml --schedule
```

The command starts a small web server on your computer and opens `http://127.0.0.1:8750/` in your browser.
From there you can:

- **Create and edit jobs with a form**: the kind of job, the start addresses, the record and "next page" selectors,
  the fields (selector, attribute, type, regex...), keywords, the schedule (every hour, every day at a given time,
  weekdays, once a week, or any cron expression, with the next three runs shown) and the output files.
  Three examples (products on a listing, pages about a subject, news feeds) give a starting point.
- **Test a job on its first page** before saving it: the records it finds, and the warnings (for example a selector
  that matches nothing). Nothing is stored.
- **Run a job** and follow its log live; the dashboard shows each job's last run, schedule and next run.
- **Browse the results**: search the records of the last run or every record ever seen, see the new and changed
  records (old and new value side by side), the history of runs, and the report and export files, to open or download.
  Any format can be rebuilt from the last run in one click.
- **Start and stop the built-in scheduler**. It runs while `scrapeflow web` runs, and only one scheduler can run per
  project, whether it was started here or with `scrapeflow schedule`.
- **Change the settings** and check whether a site's robots.txt lets you collect a page.

The page is in English or French (it follows your browser; the button at the top switches).

Every change is checked before it is written to the project file, so the command line keeps working with the same
file. The web app rewrites the file without its comments; the first save of a session keeps the previous version as
`project.yml.bak`.

| Option | Meaning |
|---|---|
| `--port 8750` | Port to listen on. |
| `--host 127.0.0.1` | Address to listen on. The default only accepts this computer. |
| `--token TOKEN` | Access token. With any `--host` other than this computer, a token is required and one is made up if you give none; the address printed at start-up contains it. |
| `--schedule` | Start the built-in scheduler at once. |
| `--no-browser` | Do not open a browser. |

**Security.** Anyone who can open the page can make your computer download web pages and write files in the project
folder, so keep the default `--host`. To use it from another device, prefer an SSH tunnel
(`ssh -L 8750:127.0.0.1:8750 you@server`); if you do use `--host 0.0.0.0`, keep the token private and use it only on a
network you trust, because the page is served over plain HTTP. The page refuses requests from other web sites, checks
the `Host` header against DNS rebinding, and shows the content of scraped pages as text only.

## The project file

A project is a YAML (or JSON) file with `settings` and a list of `jobs`.

```yaml
settings:
  user_agent: "scrapeflow/1.0 (+https://github.com/your-name/your-project)"
  delay: 2
  database: data/scrapeflow.db
  output_dir: output
  timezone: Indian/Antananarivo

jobs:
  - name: books
    type: list
    start_urls:
      - https://books.toscrape.com/catalogue/category/books/travel_2/index.html
    item: article.product_pod
    fields:
      title: {selector: "h3 a", attr: title}
      price: {selector: "p.price_color", type: price}
      in_stock: {selector: "p.instock.availability", type: bool}
      url: {selector: "h3 a", attr: href, type: url}
    key: url
    next_page: li.next a
    schedule: "0 7 * * *"
    outputs: [html, csv, sql]
    sql_dialect: postgresql
```

More complete examples are in [`examples/`](examples): book prices, pages about a subject, news feeds and shop products.

### Settings

| Option | Default | Meaning |
|---|---|---|
| `user_agent` | `scrapeflow/1.1.0 (+https://github.com/jnandritsilavo/scrapeflow)` | Sent with every request. Put a way to contact you in it. Its first word is the name robots.txt rules are matched against. |
| `delay` | `1` | Minimum seconds between two requests to the same site. At least `0.5`. A larger `Crawl-delay` or `Request-rate` in robots.txt wins. |
| `timeout` | `20` | Seconds to wait for a server. |
| `retries` | `3` | Extra attempts after a network error, a `429` or a `5xx` answer. |
| `max_pages` | `100` | Page limit per job and per run (a job can set its own). |
| `max_bytes` | `10485760` | Pages larger than this (10 MB) are refused. |
| `database` | `data/scrapeflow.db` | SQLite file with the history of runs and items. |
| `output_dir` | `output` | Where reports and exports are written. |
| `timezone` | this computer's | Time zone of the schedules, for example `Indian/Antananarivo` or `Europe/Paris`. |
| `headers` | none | Extra HTTP headers, for example `{Accept-Language: fr}`. |
| `log_file` | none | Also write the log to this file (rotated at 2 MB, 5 files kept). |

### Jobs

| Option | Jobs | Meaning |
|---|---|---|
| `name` | all | Letters, digits and `_`. Also the name of the SQL table. |
| `type` | all | `list` (default), `crawl` or `feed`. |
| `start_urls` | all | One or more `http(s)` addresses (`url` works for a single one). |
| `description` | all | Shown at the top of the report. |
| `fields` | all | Values to extract; see [Fields](#fields). For `crawl` jobs they are read from each kept page. |
| `keywords` | all | Keep only the records (or pages) that mention these words. Whole words, upper or lower case. |
| `match` | all | `any` (default): at least one keyword. `all`: every keyword. |
| `key` | all | Field that identifies a record between runs, usually its URL. Default: `url` for `crawl` and `feed`, all fields for `list`. |
| `max_pages` | all | Page limit for this job. |
| `schedule` | all | When the scheduler runs the job; see [Scheduling](#scheduling). |
| `outputs` | all | Any of `html`, `markdown`, `csv`, `json`, `sql`, `sqlite`. Default: `[html, csv]`. |
| `sql_dialect` | all | For the `sql` output: `sqlite` (default), `postgresql` or `mysql`. |
| `enabled` | all | `false` skips the job in `run` and `schedule` unless it is named with `--job`. |
| `item` | list | CSS selector of one record, for example `article.product_pod`. |
| `next_page` | list | CSS selector of the "next page" link (or of an element that contains it). |
| `max_depth` | crawl | How many links away from the start pages to go (default `2`). |
| `follow` | crawl | CSS selector of the links to follow (default: every `a[href]`). |
| `allow` / `deny` | crawl | Regular expressions: follow only the URLs that match one of `allow`, never those that match `deny`. |
| `same_domain` | crawl | Stay on the sites of the start URLs (default `true`). |
| `extract_products` | crawl | Read schema.org product data from each page (default `true`); the values appear as `product_name`, `product_price`... |
| `products_only` | crawl | Keep only the pages that describe a product. |

What a `crawl` record holds: `url`, `title`, `description`, `h1`, `canonical`, `language`, `published`, `matched_keywords`,
`snippet` (the text around the first keyword), `word_count`, `depth`, your own fields and the `product_*` fields.

What a `feed` record holds: `title`, `url`, `summary`, `published`, `author`, `categories`, `guid`, `feed`, `matched_keywords`.

### Fields

A field is either a CSS selector (the text of the first matching element) or a mapping:

```yaml
fields:
  title: "h3 a"                                    # shorthand: text of the first match
  url: {selector: "h3 a", attr: href, type: url}   # attribute, made absolute
  price: {selector: ".price", type: price}         # "1 250 000 Ar" -> 1250000
  tags: {selector: ".tag", all: true}              # every match, as a list
  sku: {selector: ".ref", regex: "SKU:\\s*(\\S+)"} # first group of the regex
  stock: {selector: ".stock", type: bool}          # "Out of stock" -> false
  name: {selector: "h1", required: true}           # records without it are dropped
  note: {selector: ".note", default: "-"}
```

| Option | Meaning |
|---|---|
| `selector` | CSS selector, searched inside the record (or the whole page for `crawl`). Without it, the record element itself. |
| `attr` | Attribute to read (`href`, `src`, `content`, `class`...), `text` (default) or `html`. |
| `type` | `text`, `html`, `int`, `float` (or `number`), `price`, `url`, `date` (ISO 8601), `bool`. |
| `regex` | Keep the first group (or the whole match) of this regular expression. No match gives no value. |
| `all` | `true` returns every match as a list (joined with ` | ` in CSV). |
| `default` | Value when nothing is found. |
| `required` | Drop the record when this field is empty. |

Use `scrapeflow preview project.yml --job NAME` while writing selectors: it downloads one page (or `--pages N`),
prints the records as JSON lines and warns when the `item` selector matches nothing.

## Outputs

| Format | File | Content |
|---|---|---|
| `html` | `<job>-<time>.html` | Summary, figures (min, average, max of numeric fields), keyword counts, changes since the previous run, the records (first 500) and any problems. One self-contained file. |
| `markdown` | `<job>-<time>.md` | The same report in Markdown, to paste into a wiki, an issue or a chat. |
| `csv` | `<job>-<time>.csv` | UTF-8 with a BOM, so Excel shows accents correctly. |
| `json` | `<job>-<time>.json` | `{"generated_at", "job", "run_id", "status", "count", "items": [...]}` |
| `sql` | `<job>-<time>.sql` | `CREATE TABLE IF NOT EXISTS` plus one `INSERT` per record in a transaction. With a `key`, the inserts are upserts (`ON CONFLICT ... DO UPDATE` or `ON DUPLICATE KEY UPDATE`), so loading the file again updates the rows. |
| `sqlite` | `<job>.sqlite` | A stand-alone SQLite file with one table named after the job, updated in place at every run. New fields become new columns. |

Load a SQL export:

```bash
psql -d mydb -f output/books/books-latest.sql
mysql mydb < output/books/books-latest.sql
sqlite3 books.db < output/books/books-latest.sql
```

`scrapeflow report project.yml --job books --format sql --output books.sql` rebuilds any output from the last run
stored in the database, without downloading anything.

## Scheduling

`schedule` takes a standard five-field cron expression, *minute hour day-of-month month day-of-week*,
or a macro:

| Expression | Runs |
|---|---|
| `0 7 * * *` | every day at 07:00 |
| `*/30 7-22 * * *` | every 30 minutes from 07:00 to 22:59 |
| `30 6 * * mon-fri` | at 06:30 on weekdays |
| `0 8 1,15 * *` | at 08:00 on the 1st and the 15th |
| `@hourly`, `@daily`, `@weekly`, `@monthly`, `@yearly` | as named (daily, weekly... at midnight) |

As in cron, when both the day of the month and the day of the week are restricted, a day matches if either does.

### Built-in scheduler

```bash
scrapeflow schedule project.yml --list   # next run of each job
scrapeflow schedule project.yml          # run until Ctrl+C (or SIGTERM)
```

It reloads the project file before each run, so changes to a job apply at its next run; restart the scheduler
after changing a `schedule`. A lock file next to the database
stops a second scheduler from starting on the same project. A run that takes longer than the interval does not pile up:
the next run is the next scheduled time after it ends.

To keep it running in the background, print a ready-made setup:

```bash
scrapeflow schedule project.yml --print systemd   # Linux service that restarts on failure
scrapeflow schedule project.yml --print windows   # Task Scheduler entry started when you sign in
```

### cron instead

If you prefer one cron line per job (no process running between jobs):

```bash
scrapeflow schedule project.yml --print cron
# 0 7 * * * cd /home/me/scraping && /usr/bin/python3 -m scrapeflow run /home/me/scraping/project.yml --job books
```

Paste the lines into `crontab -e`.

### Docker

```bash
docker compose up -d        # runs "scrapeflow schedule /data/scrapeflow.yml" with this folder mounted on /data
docker compose --profile web up -d web   # the web app on http://127.0.0.1:8750/ (the address with the token is in "docker compose logs web")
docker compose run --rm scrapeflow run /data/scrapeflow.yml --job books
```

## Being a good citizen

Scraping is welcome on many sites and unwelcome on others. scrapeflow is built to stay on the right side:

- **robots.txt is always obeyed**, for every page and for every redirect target. There is no option to turn this off.
  If robots.txt cannot be reached (a `5xx` answer or a network error), the site is treated as closed, as
  [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309) asks; a missing robots.txt (`404`) means everything is allowed.
- **Rate limits**: at least `delay` seconds between requests to the same site (never less than 0.5 s), or the site's
  own `Crawl-delay` / `Request-rate` when it is longer. A `429` answer doubles the delay for that site for the rest of
  the run, and `Retry-After` is honoured; if the server asks for a wait longer than two minutes, the page is skipped.
- **Retries** use exponential backoff and stop after `retries` attempts. `4xx` errors other than `429` are not retried.
- **Identify yourself**: change `user_agent` so that site owners can reach you instead of blocking you.
- **Limits**: `max_pages` per run and `max_bytes` per page; images, PDFs, archives and other files are not followed.

Check a site before adding it:

```bash
scrapeflow robots https://example.com/some/page --user-agent "mybot/1.0"
```

You are still responsible for what you collect: read the site's terms of use, prefer an official API or data export
when there is one, do not collect personal data without a lawful reason (GDPR in Europe, law 2014-038 in Madagascar
and similar laws elsewhere), and respect copyright when you republish content.

### What scrapeflow does not do

- It does not run JavaScript. Pages that build their content in the browser show little to scrapeflow; look for the
  JSON API the page calls, an RSS feed or the schema.org data in the HTML instead.
- It does not sign in, solve CAPTCHAs, rotate proxies or hide what it is.

## The database

Every job shares one SQLite file (`settings.database`) with three tables:

| Table | Content |
|---|---|
| `runs` | One row per run: job, start and end time, status (`ok`, `partial`, `failed`), pages, items, new and changed counts, errors. |
| `items` | The latest version of every record ever seen (`data` is JSON), with `first_seen`, `last_seen` and the run ids. |
| `changes` | One row per new record (`kind = 'new'`) and per changed field (`kind = 'changed'`, with `old_value` and `new_value`). |

Examples:

```sql
-- price history of the books
SELECT c.at, json_extract(i.data, '$.title') AS title, c.old_value, c.new_value
FROM changes c JOIN items i ON i.job = c.job AND i.item_key = c.item_key
WHERE c.job = 'books' AND c.field = 'price' ORDER BY c.at;

-- records not seen in the last three runs
SELECT item_key, last_seen FROM items
WHERE job = 'books'
  AND last_run < (SELECT MIN(id) FROM (SELECT id FROM runs WHERE job = 'books' ORDER BY id DESC LIMIT 3));
```

`scrapeflow history project.yml` lists the last runs.

## Command reference

| Command | Purpose |
|---|---|
| `scrapeflow init [FILE] [--force]` | Write a commented sample project. |
| `scrapeflow validate PROJECT` | Check a project file and list its jobs. |
| `scrapeflow preview PROJECT --job NAME [--pages N] [--limit N]` | Try a job without saving anything. |
| `scrapeflow run PROJECT [--job NAME]... [--format FMT]... [--max-pages N] [--no-output]` | Run jobs now. |
| `scrapeflow schedule PROJECT [--list] [--print cron\|systemd\|windows]` | Run jobs at their times, or show the next runs or a system setup. |
| `scrapeflow report PROJECT --job NAME [--format FMT] [--output FILE]` | Rebuild a report or export from the last run. |
| `scrapeflow history PROJECT [--job NAME] [--limit N]` | List past runs. |
| `scrapeflow robots URL [--user-agent UA]` | Check whether robots.txt allows a URL and the delay it asks for. |
| `scrapeflow web [PROJECT] [--host H] [--port N] [--token T] [--schedule] [--no-browser]` | Manage jobs and results in a browser. |

Add `-v` for a detailed log or `-q` for warnings only. Exit codes: `0` success, `1` a job had errors (or a URL is
not allowed), `2` invalid project file or arguments.

## Using it from Python

```python
from scrapeflow.config import load_project
from scrapeflow.runner import Runner

project = load_project("project.yml")
with Runner(project) as runner:
    result = runner.run_job(project.job("books"))
    print(result.run.status, len(result.items), "items")
    for item in result.items[:3]:
        print(item["title"], item["price"])
```

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

The tests start a small web site on `127.0.0.1` and need no Internet access. GitHub Actions runs them on Linux and
Windows with Python 3.9, 3.11 and 3.13, and builds the Docker image.

## License

[MIT](LICENSE)
