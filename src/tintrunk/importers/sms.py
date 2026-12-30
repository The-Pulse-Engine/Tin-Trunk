"""SMS: the XML file from the Android app SMS Backup & Restore.

Written from the field list of the maker, not from a new export (30 December 2026):
https://synctech.com.au/sms-backup-restore/fields-in-xml-backup-files/
MMS messages are counted and left out. Their attachments are inside the XML.
"""

import re
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import IO, cast
from xml.etree.ElementTree import Element, ParseError, XMLPullParser

from tintrunk.export import Export
from tintrunk.importers.base import Message

START = re.compile(rb"<smses[\s/>]")
CHUNK = 1 << 16
MAX_ITEM = 32 << 20  # bytes of one tag, because the parser holds an attachment in memory
RECEIVED, SENT = "1", "2"  # the other types are drafts and messages that were not sent

# The app writes an emoji as two halves, such as &#55357;&#56832;. XML does not allow a half.
NUMBERS = re.compile(rb"(?:&#\d{1,7};)+")
FIRST_HALF = rb"&#(?:5529[6-9]|55[3-9]\d\d|56[0-2]\d\d|563[01]\d);"
CUT = re.compile(rb"(?:" + FIRST_HALF + rb")?(?:&(?:#\d{0,7})?)?\Z")


class Sms:
    name = "sms"

    def detect(self, export: Export) -> bool:
        return any(_is_backup(export, n) for n in export.names())

    def read(self, export: Export) -> Iterator[Message]:
        for name in export.names():
            if _is_backup(export, name):
                with export.open(name) as file:
                    for item in _items(file, export):
                        if message := _message(item, export):
                            yield message


def _is_backup(export: Export, name: str) -> bool:
    if not name.lower().endswith(".xml"):
        return False
    with export.open(name) as file:
        return START.search(file.read(4096)) is not None


def _message(item: Element, export: Export) -> Message | None:
    if item.tag == "mms":
        export.skipped["MMS messages"] += 1
        return None
    kind, body = item.get("type"), item.get("body")
    if kind not in (RECEIVED, SENT):
        export.skipped["drafts and unsent messages"] += 1
        return None
    if not body:
        export.skipped["messages without text"] += 1
        return None
    name = item.get("contact_name")
    if name in (None, "", "null", "(Unknown)"):
        name = item.get("address")
    chat = name or "(unknown number)"
    return Message(
        chat=chat,
        sender="Me" if kind == SENT else chat,  # the backup does not have the owner's name
        sent_at=datetime.fromtimestamp(int(item.attrib["date"]) / 1000, UTC),
        body=body,
    )


def _items(file: IO[bytes], export: Export) -> Iterator[Element]:
    """Each sms and mms element. The parser forgets an element after its use."""
    parser: XMLPullParser[Element] = XMLPullParser(("start", "end"))
    root: Element | None = None
    waiting = 0
    try:
        for data in _repaired(file):
            waiting += len(data)
            parser.feed(data)
            if not data:
                parser.close()
            for event, item in cast(Iterator[tuple[str, Element]], parser.read_events()):
                waiting = 0
                if root is None:
                    root = item
                elif event == "end":
                    if item.tag in ("sms", "mms"):
                        yield item
                        root.clear()
                    item.clear()
            if waiting > MAX_ITEM:
                raise export.error("an attachment is too large, so make a backup without media")
    except ParseError:
        raise export.error("the file is not complete or is not valid XML") from None


def _repaired(file: IO[bytes]) -> Iterator[bytes]:
    """The file in pieces, with each emoji as one number. The last piece is empty."""
    rest = b""
    while chunk := file.read(CHUNK):
        data = rest + chunk
        # Keep a number that goes on in the next chunk, and the first half of an emoji.
        cut = CUT.search(data, max(0, len(data) - 32))
        end = cut.start() if cut else len(data)
        rest = data[end:]
        if end:
            yield NUMBERS.sub(_join, data[:end])
    if rest:
        yield NUMBERS.sub(_join, rest)
    yield b""


def _join(match: re.Match[bytes]) -> bytes:
    codes = [int(n) for n in re.findall(rb"\d+", match[0])]
    halves = "".join(chr(c) if c <= 0x10FFFF else "\ufffd" for c in codes)
    text = halves.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    return "".join(f"&#{ord(c)};" if _allowed(c) else "&#65533;" for c in text).encode()


def _allowed(char: str) -> bool:
    """XML refuses most control characters, also when they are written as a number."""
    return char in "\t\n\r" or (char >= " " and char not in "\ufffe\uffff")
