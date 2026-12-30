"""The command line."""

import argparse
import csv
import re
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tintrunk import __version__, forget, people, pipeline, store, substring
from tintrunk.errors import TinTrunkError
from tintrunk.importers import IMPORTERS
from tintrunk.search import EXACT, PARTIAL, Filters, search


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty() and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # Windows uses an old encoding for a pipe
    args = _parser().parse_args(argv)
    try:
        if args.command == "importers":
            print("\n".join(i.name for i in IMPORTERS))
            return 0
        with closing(store.connect(args.home)) as con:
            return int(args.run(con, args))
    except TinTrunkError as error:
        print(f"tintrunk: {printable(str(error))}", file=sys.stderr)
    except (OSError, sqlite3.Error) as error:
        print(f"tintrunk: {error}", file=sys.stderr)
    except KeyboardInterrupt:
        print("tintrunk: stopped", file=sys.stderr)
    return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tintrunk", description="Search all your chats.")
    parser.add_argument("--version", action="version", version=f"tintrunk {__version__}")
    parser.add_argument(
        "--home", type=Path, default=store.default_home(), help="the folder of the database"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add", help="import an export: a ZIP file, a folder or a file")
    add.add_argument("path", type=Path)
    add.add_argument(
        "--tz", type=_zone, metavar="+05:30", help="time zone of the phone, if not the computer's"
    )
    add.set_defaults(run=_add)

    find = commands.add_parser("find", help="search all chats")
    find.add_argument("query")
    find.add_argument("--from", dest="sender", default="", help="a part of the sender's name")
    find.add_argument("--chat", default="", help="a part of the chat's name")
    find.add_argument("--app", default="", help="for example whatsapp")
    find.add_argument("--after", metavar="DATE", help="on this day or later, such as 2025-01-31")
    find.add_argument("--before", metavar="DATE", help="before this day")
    find.add_argument("--exact", action="store_true", help="only show exact whole words")
    find.add_argument("--limit", type=int, default=50)
    find.add_argument(
        "--csv",
        type=Path,
        metavar="FILE",
        help="write the first 50 hits or --limit hits to a CSV file",
    )
    find.add_argument(
        "--force", action="store_true", help="allow --csv to replace an existing file"
    )
    find.set_defaults(run=_find)

    parts = commands.add_parser("substring", help="manage part-of-word search")
    parts.add_argument("action", choices=("on", "off", "status"))
    parts.set_defaults(run=_substring)
    commands.add_parser("list", help="show the imported chats").set_defaults(run=_list)

    person = commands.add_parser("people", help="manage names for the same person")
    actions = person.add_subparsers(required=True)
    merge = actions.add_parser("merge", help="join two people by their full names")
    merge.add_argument("first")
    merge.add_argument("second")
    merge.set_defaults(run=_merge)
    actions.add_parser("split", help="undo the last merge").set_defaults(run=_split)

    delete = commands.add_parser("forget", help="delete a chat or a person from the database")
    delete.add_argument("name", help="the full name")
    delete.add_argument("--person", action="store_true", help="the name is a person, not a chat")
    delete.add_argument("--app", default="")
    delete.add_argument("--yes", action="store_true", help="do not ask")
    delete.set_defaults(run=_forget)

    page = commands.add_parser("open", help="start the web page in your browser")
    page.add_argument("--port", type=int, default=0)
    page.add_argument("--no-browser", action="store_true", help="only print the link")
    page.set_defaults(run=_open)

    commands.add_parser("importers", help="list the supported apps")
    return parser


def _add(con: sqlite3.Connection, args: argparse.Namespace) -> int:
    summary = pipeline.add(con, args.path, args.tz)
    print(f"{summary.app}: {summary.added} new of {summary.read} messages")
    for what, number in summary.skipped.items():
        print(f"skipped {number} {what}")
    for note in summary.notes:
        print(note)
    return 0


def _substring(con: sqlite3.Connection, args: argparse.Namespace) -> int:
    if args.action == "on" and not substring.enabled(con):
        pages = con.execute("PRAGMA page_count").fetchone()[0]
        size = pages * con.execute("PRAGMA page_size").fetchone()[0]
        print(f"The index may double the database size (about {size / 1024:,.0f} KiB extra).")
        try:
            answer = input("Type yes to build the index: ")
        except EOFError:
            answer = ""
        if answer.strip().lower() == "yes":
            substring.enable(con)
    elif args.action == "off":
        substring.disable(con)
    print("Part-of-word search is on." if substring.enabled(con) else "Part-of-word search is off.")
    return 0


def _find(con: sqlite3.Connection, args: argparse.Namespace) -> int:
    filters = Filters(
        args.sender,
        args.chat,
        args.app,
        pipeline.parse_day(args.after) if args.after else None,
        pipeline.parse_day(args.before) if args.before else None,
    )
    hits = search(con, args.query, filters, exact=args.exact, limit=max(1, args.limit))
    if args.csv:
        with args.csv.open("w" if args.force else "x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["date", "app", "chat", "sender", "text"])
            for hit in hits:
                when = datetime.fromtimestamp(hit.sent_at / 1000).strftime("%Y-%m-%d %H:%M")
                cells = (when, hit.app, hit.chat, hit.sender, hit.body)
                writer.writerow(
                    "'" + c if c.lstrip().startswith(("=", "+", "-", "@")) else c for c in cells
                )
        return 0
    heading = ""
    for hit in hits:
        section = "Parts of words" if hit.level == PARTIAL else "Other spellings"
        if hit.level != EXACT and section != heading:
            heading = section
            print(f"\n{heading}\n")
        when = datetime.fromtimestamp(hit.sent_at / 1000).strftime("%Y-%m-%d %H:%M")
        print(printable(f"{when}  {hit.app}  {hit.chat}  {hit.sender}: {hit.body}"))
    if not hits:
        print("No message found.")
    return 0


def _list(con: sqlite3.Connection, args: argparse.Namespace) -> int:
    rows = con.execute(
        "SELECT c.app, c.title, count(m.id) FROM chats c LEFT JOIN messages m ON m.chat_id = c.id"
        " GROUP BY c.id ORDER BY c.app, c.title"
    )
    for app, title, number in rows:
        print(printable(f"{app}  {title}  ({number} messages)"))
    return 0


def _choose_person(con: sqlite3.Connection, name: str) -> int:
    choices = people.choices(con, name)
    if len(choices) == 1:
        return next(iter(choices))
    for number, apps in enumerate(choices.values(), 1):
        print(printable(f"{number}. {name} ({', '.join(apps)})"))
    try:
        answer = int(input("Choose a person by number: "))
    except (ValueError, EOFError):
        answer = 0
    if not 1 <= answer <= len(choices):
        raise TinTrunkError("invalid choice, nothing was merged")
    return list(choices)[answer - 1]


def _merge(con: sqlite3.Connection, args: argparse.Namespace) -> int:
    version = people.version(con)
    first = _choose_person(con, args.first)
    second = _choose_person(con, args.second)
    people.merge(con, first, second, version)
    print("Merged. Use tintrunk people split to undo.")
    return 0


def _split(con: sqlite3.Connection, args: argparse.Namespace) -> int:
    people.split(con)
    print("Undid the last merge.")
    return 0


def _forget(con: sqlite3.Connection, args: argparse.Namespace) -> int:
    find = forget.find_person if args.person else forget.find_chat
    where = forget.PERSON if args.person else forget.CHAT
    found = find(con, args.name, args.app)
    number = forget.count(con, where, found)
    if not args.yes:
        print(f"This deletes {number} messages. You can only get them back from the export file.")
        try:
            answer = input("Type yes to delete: ")
        except EOFError:
            answer = ""
        if answer.strip().lower() != "yes":
            print("Nothing was deleted.")
            return 1
    forget.forget(con, where, found)
    print(f"Deleted {number} messages.")
    return 0


def _open(con: sqlite3.Connection, args: argparse.Namespace) -> int:
    from tintrunk.web.server import run  # only this command needs the server

    run(args.home, args.port, browser=not args.no_browser)
    return 0


def _zone(text: str) -> timezone:
    match = re.fullmatch(r"([+-])(\d{2}):(\d{2})", text)
    if not match or int(match[2]) > 14 or int(match[3]) > 59:
        raise argparse.ArgumentTypeError("write the time zone as +05:30")
    offset = timedelta(hours=int(match[2]), minutes=int(match[3]))
    return timezone(-offset if match[1] == "-" else offset)


def printable(text: str) -> str:
    """Remove control characters, because a message can contain commands for the terminal."""
    return "".join(c if c >= " " and not "\x7f" <= c <= "\x9f" else " " for c in text)
