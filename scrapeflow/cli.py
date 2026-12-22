"""Command line interface."""

from __future__ import annotations

import argparse
import json
import logging
import logging.handlers
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .config import OUTPUT_FORMATS, SAMPLE_PROJECT, ConfigError, Project, load_project
from .fetcher import Fetcher, robots_agent_token
from .runner import Runner
from .schedule import Scheduler, SingleInstance, cron_lines, systemd_units, windows_task
from .store import Store

log = logging.getLogger("scrapeflow")

EXIT_OK, EXIT_JOB_ERRORS, EXIT_USAGE = 0, 1, 2


def setup_logging(verbosity: int, log_file: Optional[Path] = None) -> None:
    level = logging.WARNING if verbosity < 0 else logging.DEBUG if verbosity > 0 else logging.INFO
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.DEBUG)
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(level)
    console.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S"))
    root.addHandler(console)
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.handlers.RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
        fh.setLevel(logging.INFO)
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s %(message)s"))
        root.addHandler(fh)
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def _project(args) -> Project:
    project = load_project(args.project)
    if project.settings.log_file and not getattr(args, "_logging_done", False):
        setup_logging(args.verbose - args.quiet, project.resolve(project.settings.log_file))
    return project


def _selected_jobs(project: Project, names: Optional[List[str]]):
    if names:
        return [project.job(n) for n in names]
    return [j for j in project.jobs if j.enabled]


# -- commands --------------------------------------------------------------------------


def cmd_init(args) -> int:
    path = Path(args.path)
    if path.exists() and not args.force:
        print(f"{path} already exists (use --force to replace it)", file=sys.stderr)
        return EXIT_USAGE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(SAMPLE_PROJECT, encoding="utf-8")
    print(f"Wrote {path}. Edit it, then try: scrapeflow preview {path} --job books")
    return EXIT_OK


def cmd_validate(args) -> int:
    project = _project(args)
    print(f"{args.project}: OK, {len(project.jobs)} job(s)")
    for j in project.jobs:
        extra = f", schedule {j.schedule!r}" if j.schedule else ""
        state = "" if j.enabled else " (disabled)"
        print(f"  - {j.name}: {j.type}, {len(j.start_urls)} start URL(s), outputs {', '.join(j.outputs)}{extra}{state}")
    return EXIT_OK


def cmd_run(args) -> int:
    project = _project(args)
    jobs = _selected_jobs(project, args.job)
    if args.format:
        for j in jobs:
            j.outputs = args.format
    status = EXIT_OK
    with Runner(project) as runner:
        for job in jobs:
            result = runner.run_job(job, write_outputs=not args.no_output, max_pages=args.max_pages)
            r = result.run
            print(f"{job.name}: {r.status} - {r.items} item(s), {r.new_items} new, {r.changed_items} changed, "
                  f"{r.pages} page(s), {len([e for e in r.errors if not e.startswith('warning:')])} error(s)")
            for p in result.outputs:
                print(f"  {p}")
            if r.status != "ok":
                status = EXIT_JOB_ERRORS
    return status


def cmd_preview(args) -> int:
    project = _project(args)
    job = project.job(args.job)
    with Runner(project, store=Store(":memory:")) as runner:
        collected = runner.collect(job, max_pages=args.pages)
    for w in collected.warnings:
        print(f"warning: {w}", file=sys.stderr)
    for e in collected.errors:
        print(f"error: {e}", file=sys.stderr)
    shown = collected.items[: args.limit]
    for item in shown:
        print(json.dumps(item, ensure_ascii=False, default=str))
    print(f"-- {len(collected.items)} item(s) from {collected.pages} page(s); {len(shown)} shown", file=sys.stderr)
    return EXIT_OK if collected.items else EXIT_JOB_ERRORS


def cmd_report(args) -> int:
    project = _project(args)
    job = project.job(args.job)
    with Runner(project) as runner:
        path = runner.report_from_store(job, args.format, Path(args.output) if args.output else None)
    print(path)
    return EXIT_OK


def cmd_history(args) -> int:
    project = _project(args)
    with Store(project.resolve(project.settings.database)) as store:
        runs = store.runs(args.job, args.limit)
    if not runs:
        print("No runs yet.")
        return EXIT_OK
    print(f"{'id':>5}  {'job':<20} {'started (UTC)':<26} {'status':<8} {'pages':>5} {'items':>6} {'new':>5} {'chg':>5} {'err':>4}")
    for r in runs:
        errors = len([e for e in r.errors if not e.startswith("warning:")])
        print(f"{r.run_id:>5}  {r.job:<20} {r.started_at:<26} {r.status:<8} {r.pages:>5} {r.items:>6} {r.new_items:>5} {r.changed_items:>5} {errors:>4}")
    return EXIT_OK


def cmd_schedule(args) -> int:
    project = _project(args)
    schedules = {j.name: j.schedule for j in project.jobs if j.enabled and j.schedule}
    if not schedules:
        print("No enabled job has a 'schedule'.", file=sys.stderr)
        return EXIT_USAGE
    path = Path(args.project).resolve()

    if args.print:
        if args.print == "cron":
            print(cron_lines(path, schedules, project.resolve(project.settings.log_file) if project.settings.log_file else None), end="")
        elif args.print == "systemd":
            print(systemd_units(path), end="")
        else:
            print(windows_task(path), end="")
        return EXIT_OK

    def run_one(name: str) -> None:
        # a fresh project, fetcher and database connection for every run:
        # edits to the project file apply at the next run
        fresh = load_project(path)
        with Runner(fresh) as runner:
            runner.run_job(fresh.job(name))

    scheduler = Scheduler(schedules, run_one, project.settings.timezone)
    if args.list:
        for when, name in scheduler.upcoming():
            print(f"{when.isoformat(timespec='minutes')}  {name}  ({schedules[name]})")
        return EXIT_OK
    lock = project.resolve(project.settings.database).with_suffix(".lock")
    try:
        with SingleInstance(lock):
            log.info("scheduler started for %s (%d job(s)); press Ctrl+C to stop", path.name, len(schedules))
            scheduler.run_forever()
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return EXIT_USAGE
    return EXIT_OK


def cmd_robots(args) -> int:
    fetcher = Fetcher(user_agent=args.user_agent, delay=0.5)
    try:
        ok = fetcher.allowed(args.url)
        delay = fetcher.host_delay(args.url)
    finally:
        fetcher.close()
    print(f"{args.url}: {'allowed' if ok else 'NOT allowed'} for user agent {robots_agent_token(args.user_agent)!r}; "
          f"at least {max(delay, 0.5):.1f}s between requests")
    return EXIT_OK if ok else EXIT_JOB_ERRORS


def cmd_web(args) -> int:
    from .web import make_server  # only loaded for this command

    project_path = Path(args.project)
    try:
        server, app, url = make_server(project_path, host=args.host, port=args.port, token=args.token)
    except OSError as exc:
        print(f"error: cannot listen on {args.host}:{args.port} ({exc}); try another --port", file=sys.stderr)
        return EXIT_USAGE
    if args.schedule:
        try:
            app.scheduler.start()
        except Exception as exc:  # no schedule, or another scheduler already runs
            print(f"warning: scheduler not started: {getattr(exc, 'message', exc)}", file=sys.stderr)
    print(f"scrapeflow web app for {project_path.resolve()}")
    print(f"Open {url}")
    if app.token and args.host not in ("127.0.0.1", "localhost", "::1"):
        print("Anyone who can reach this address and knows the token can run jobs: keep the token private.")
    print("Press Ctrl+C to stop.")
    if not args.no_browser:
        try:
            import webbrowser

            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.close()
    return EXIT_OK


# -- parser ------------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-v", "--verbose", action="count", default=0, help="more details in the log")
    common.add_argument("-q", "--quiet", action="count", default=0, help="only warnings and errors")

    parser = argparse.ArgumentParser(
        prog="scrapeflow",
        description="Polite, configurable web scraping with reports, SQL exports and scheduling.",
        parents=[common],
    )
    parser.add_argument("--version", action="version", version=f"scrapeflow {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    p = sub.add_parser("init", parents=[common], help="write a sample project file")
    p.add_argument("path", nargs="?", default="scrapeflow.yml")
    p.add_argument("--force", action="store_true", help="replace an existing file")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("validate", parents=[common], help="check a project file")
    p.add_argument("project")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("run", parents=[common], help="run jobs now")
    p.add_argument("project")
    p.add_argument("-j", "--job", action="append", help="job to run (repeatable; default: all enabled jobs)")
    p.add_argument("-f", "--format", action="append", choices=OUTPUT_FORMATS, help="outputs to write instead of the job's own (repeatable)")
    p.add_argument("--max-pages", type=int, help="page limit for this run")
    p.add_argument("--no-output", action="store_true", help="store the results in the database only")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("preview", parents=[common], help="try a job's selectors without saving anything")
    p.add_argument("project")
    p.add_argument("-j", "--job", required=True)
    p.add_argument("--pages", type=int, default=1, help="pages to download (default 1)")
    p.add_argument("--limit", type=int, default=10, help="records to print (default 10)")
    p.set_defaults(func=cmd_preview)

    p = sub.add_parser("report", parents=[common], help="rebuild a report or export from the last run")
    p.add_argument("project")
    p.add_argument("-j", "--job", required=True)
    p.add_argument("-f", "--format", choices=OUTPUT_FORMATS, default="html")
    p.add_argument("-o", "--output", help="file to write (default: the job's output folder)")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("history", parents=[common], help="list past runs")
    p.add_argument("project")
    p.add_argument("-j", "--job")
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_history)

    p = sub.add_parser("schedule", parents=[common], help="run jobs at their scheduled times (or print a system scheduler setup)")
    p.add_argument("project")
    p.add_argument("--list", action="store_true", help="show the next run of each job and exit")
    p.add_argument("--print", choices=("cron", "systemd", "windows"), help="print a setup for cron, systemd or Windows Task Scheduler and exit")
    p.set_defaults(func=cmd_schedule)

    p = sub.add_parser("robots", parents=[common], help="check whether robots.txt allows a URL")
    p.add_argument("url")
    p.add_argument("--user-agent", default=f"scrapeflow/{__version__}")
    p.set_defaults(func=cmd_robots)

    p = sub.add_parser("web", parents=[common], help="open the web app to manage jobs and results in a browser")
    p.add_argument("project", nargs="?", default="scrapeflow.yml", help="project file (created with sample jobs if missing)")
    p.add_argument("--host", default="127.0.0.1", help="address to listen on (default 127.0.0.1: this computer only)")
    p.add_argument("--port", type=int, default=8750, help="port (default 8750)")
    p.add_argument("--token", help="access token; one is made up when --host is not this computer")
    p.add_argument("--no-browser", action="store_true", help="do not open a browser")
    p.add_argument("--schedule", action="store_true", help="also start the built-in scheduler")
    p.set_defaults(func=cmd_web)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:  # never crash on a console that cannot show some characters (Windows code pages)
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    setup_logging(args.verbose - args.quiet)
    try:
        return args.func(args)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
