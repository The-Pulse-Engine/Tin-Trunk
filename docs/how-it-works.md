# How Tin Trunk works

This page goes through the code in small steps. You do not need to know Python to follow it. After you read it, you can explain the project to another person.

## The idea in one minute

A chat app can give you a file with all your messages. Tin Trunk reads such files from different apps and puts all messages in one place. Then you search once.

The special part is spelling. People write `kal milte hain`, `kal milthe hai` or `कल मिलते हैं`. Tin Trunk stores a second, simple version of each message, where all these spellings look the same. It searches in both.

## The path of an import

You type `tintrunk add chat.zip`.

| Step | What happens | Where |
| --- | --- | --- |
| 1 | The program reads your command. | `cli.py`, function `_add` |
| 2 | It opens the ZIP and makes sure that it is not dangerous. | `export.py`, class `Export` |
| 3 | It asks each importer: "Is this yours?" | `pipeline.py`, function `add` |
| 4 | The importer reads one message after the other. | `importers/whatsapp.py`, function `read` |
| 5 | Each message gets a search key. | `folding/`, function `fold` |
| 6 | Each message gets a fingerprint. | `pipeline.py`, function `_fingerprint` |
| 7 | The database takes 5,000 messages at a time and ignores each fingerprint that it already has. | `pipeline.py`, function `_write` |
| 8 | The search index gets the new messages. | the same function |

If something goes wrong in the middle, the database goes back to the state before the import. You never have half a chat.

## The parts of the code

### The export: `export.py`

A ZIP file can be a trap. A small one can unpack to a huge amount of data, or it can have a file path that points outside its folder. `Export` counts the bytes and refuses such paths. Importers get their files only from here, so nobody can forget this step.

### The importers: `importers/`

Each app has one file. An importer knows only the format of its app. It does not write to the main database.

The WhatsApp file is plain text. A line that starts with a date is a new message. A line without a date is a part of the message before it. The sender is the text before the first colon. A line without one, such as `Asha joined`, is from WhatsApp itself and is skipped. A colon in quote signs does not count, because the name of a group can have one.

The Instagram file has broken text: `कल` looks like `à¤à¤²`. The app wrote each byte as its own letter. The function `fix_text` joins the bytes again.

The email importer reads mbox records through `Export.open`. It extracts each
email's subject, plain text or HTML text, sender, date and message IDs. A
temporary SQLite database holds the parsed messages and reply links, so a
reply can appear before its parent without keeping the entire mailbox in
Python memory. The temporary database is closed and discarded after import.
Thread titles use the root subject plus a short ID; if the root is absent,
the first available subject is used.

### The spelling: `folding/`

A table changes `मिलते` into English letters. Then rules make it simple. For example, `th` becomes `t`, double letters become one, and most letters `a` disappear. The result is the search key.

The key is strong, so it also joins different words. `kam` (less) and `kaam` (work) get the same key. That is why the search has levels.

### The search: `search.py`

The search checks these indexes in order.

1. In the text, for the exact words. These results come first.
2. In the keys, for other spellings. A result that differs in one letter comes before the rest.
3. If you turn on part-of-word search, in a trigram index of the original text.
   It indexes runs of three characters, so shorter words still use the whole-word index.

SQLite, the database, has a part for full-text search named FTS5. It works like the index at the end of a book: it knows for each word where it is. So it does not read all messages.

### Duplicates: the fingerprint

A fingerprint is a short code that is computed from a message. The same message always gives the same code. The database refuses a code that it already has, so you can import a chat again and only the new messages are added.

WhatsApp has no number for a message, and it shows only the minute. If you send "ok" two times in one minute, the two look the same. So the program counts them: the first "ok" and the second "ok" get different codes.

### The database: `store.py`

Everything is in one file, `trunk.db`. Its folder is locked, so other users of the computer cannot read it.

The list `MIGRATIONS` has the commands that make the tables. A new version adds an entry at the end. An old database then gets only the new entries, and you keep your data.

A letter such as `é` can be stored in two ways: as one character, or as `e` plus an accent. macOS uses the second way in the names of files. The database keeps each name in the first way, and a name that you type is changed to it before the search. The fingerprint uses the name as it is in the export, so it stays the same.

### Delete: `forget.py`

A normal delete in a database only marks the space as free, and the text is still in the file. `forget` deletes the messages, makes the index again and writes the whole file again.

### The web page: `web/`

`tintrunk open` starts a small web server on your computer. Three checks protect it:

1. It answers only to `127.0.0.1`, which means "this computer".
2. Each request needs a random token that only your page knows.
3. The request must come from our page, not from another website.

A message can contain HTML code. The page always shows it as text, so it cannot run.

### Fake chats: `tools/trunkgen.py`

Tests need chats, and real chats are private. `trunkgen` makes fake ones in the format of each app.

## Questions that people ask

**Does it send my messages anywhere?** No. A test blocks all connections and then runs an import and a search.

**Is the database encrypted?** No. [`threat-model.md`](threat-model.md) says what this means for you.

**Why SQLite?** It is one file with no server, it comes with Python, and it usually finds a word in 1 million messages in a few milliseconds.

**Why does it not log in to WhatsApp?** You give it an export file. So it never needs a password, and it cannot send anything as you.
