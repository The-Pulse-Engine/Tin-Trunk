# Add an importer

An importer reads the export of one chat app and yields messages. You write one small class. The core does the rest: the database, duplicates, spelling search and errors.

This guide builds a complete importer for an invented app named Pigeon. Copy it and change it for your app.

## Before you start

1. Claim the issue. Setup is in [`CONTRIBUTING.md`](../CONTRIBUTING.md).
2. Download a new export of your own account. Services change their formats, so do not trust an old description.
3. Look at the file names and the first lines. Write down the names of the fields.

Never commit your export, and do not paste lines from it. Use invented messages.

## 1. Look at the format

A Pigeon export is a ZIP with one file, `pigeon/messages.jsonl`. Each line is one message:

```json
{"id": "p1", "room": "Family", "from": "Asha", "at": "2025-03-14T21:05:00+00:00", "text": "hello"}
```

## 2. Make fake data

Add a function to `tools/trunkgen.py`. It takes invented messages and returns the files of an export.

```python
def pigeon(chat: str, lines: list[Line]) -> dict[str, bytes]:
    rows = [
        {"id": f"p{i}", "room": chat, "from": s, "at": w.isoformat(), "text": t}
        for i, (w, s, t) in enumerate(lines)
    ]
    text = "".join(json.dumps(row) + "\n" for row in rows)
    return {"pigeon/messages.jsonl": text.encode()}
```

Add it to `samples` in the function `main` of the same file:

```python
        "pigeon.zip": pigeon("Asha", CHAT),
```

## 3. Write the importer

Create `src/tintrunk/importers/pigeon.py`:

```python
"""Pigeon: the ZIP file from Settings, Export.

Checked against a new export on 26 December 2026.
"""

import json
from collections.abc import Iterator
from datetime import datetime

from tintrunk.export import Export
from tintrunk.importers.base import Message

FILE = "pigeon/messages.jsonl"


class Pigeon:
    name = "pigeon"

    def detect(self, export: Export) -> bool:
        return FILE in export.names()

    def read(self, export: Export) -> Iterator[Message]:
        for _, line in export.lines(FILE):
            row = json.loads(line)
            if not row["text"]:
                export.skipped["messages without text"] += 1
                continue
            yield Message(
                chat=row["room"],
                sender=row["from"],
                sent_at=datetime.fromisoformat(row["at"]),
                body=row["text"],
                source_id=row["id"],
            )
```

Then add it to `src/tintrunk/importers/__init__.py`:

```python
from tintrunk.importers.pigeon import Pigeon
```

```python
IMPORTERS: list[Importer] = [WhatsApp(), Instagram(), Pigeon()]
```

## 4. Write the test

Add this to `tests/test_importers.py`:

```python
def test_pigeon(tmp_path: Path) -> None:
    name, got = read(tmp_path, "x.zip", trunkgen.pigeon("Asha", trunkgen.CHAT))
    assert (name, got[0].chat, texts(got)) == ("pigeon", "Asha", EXPECTED)
    assert got[0].sent_at == trunkgen.START
```

`read` also makes sure that no other importer claims the file.

## 5. Try it

```sh
pytest
python tools/trunkgen.py samples
tintrunk --home samples/home add samples/pigeon.zip
tintrunk --home samples/home add samples/pigeon.zip
tintrunk --home samples/home find "kal milte"
```

The second `add` must say `0 new`. Then import your own export in the same way and compare some messages with the app.

## The rules

- **Yield one message at a time.** Never collect all messages in a list. The import must stay under 200 MB of memory.
- **Open files only with `export`.** It has the limits that stop a dangerous ZIP.
- **Never put message text in an error.** Use `raise export.error("the date is not valid")`. It adds the file and the line number. If your code fails in another way, the core shows only the type of the error.

## What `export` gives you

| Call | Use it for |
| --- | --- |
| `export.names()` | The path of each file, with `/` between folders |
| `export.lines(name)` | A text file. Gives the line number and the text. |
| `export.json(name)` | A JSON file of up to 32 MB |
| `export.open(name)` | Everything else, as bytes. For example, XML with `iterparse`. |
| `export.name` | The name of the ZIP, folder or file that the user chose |
| `export.skipped["stickers"] += 1` | The summary then says `skipped 1 stickers` |
| `export.notes.append("...")` | A sentence for the summary |

An export can also be a folder or one single file. `names()` then works in the same way.

## The fields of a message

| Field | What to put in it |
| --- | --- |
| `chat` | The name that the user sees. Use the ID only if there is no name. |
| `sender` | The name, not an ID. Look it up if the export has a list of users. |
| `sent_at` | A `datetime`. Add the time zone if the export says it. If not, leave it out. The user can then give it with `--tz`. |
| `body` | The text. It can have many lines. |
| `source_id` | The app's own ID for the message. It must be unique in the **whole app**. If it is unique only in one chat, join it with the ID of the chat, such as `C42/1700000000.1`. Two messages with the same ID count as one. |
| `reply_to` | The `source_id` of the message that this one answers |
| `attachment` | The path of the file in the export |

If the app has no message ID, leave `source_id` out. The core then compares the chat, sender, time and text.

## Examples in the code

- [`whatsapp.py`](../src/tintrunk/importers/whatsapp.py): a text file, messages with many lines, no time zone and no ID
- [`instagram.py`](../src/tintrunk/importers/instagram.py): many JSON files, and text with broken encoding
- [`telegram.py`](../src/tintrunk/importers/telegram.py): one JSON file that is too large to load at once
- [`sms.py`](../src/tintrunk/importers/sms.py): one XML file, read with a parser that forgets each message after its use
