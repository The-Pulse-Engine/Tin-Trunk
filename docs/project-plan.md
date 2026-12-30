# Tin Trunk project plan

Tin Trunk puts your chat exports in one local database and finds any message fast, in English, Indian languages and Hinglish. It is a Python tool with a command line and a local web page.

## Product

Many homes in India have a tin trunk full of old letters. Tin Trunk is the same thing for your chats.

The problem: a person remembers a message but not the app. The message can be in WhatsApp, Telegram or Instagram. It can also be spelled in more than one way, such as “kal milte hain” or “kal milthe hai”.

**In scope for v0.1**

- WhatsApp and Instagram chat exports. Telegram and SMS were added later.
- One search box for all chats
- Search in Kannada, Hindi and other scripts
- Search that accepts different Hinglish spellings
- Filters for person, chat, date and app
- Second import of the same chat without duplicates

**Out of scope for v0.1**

- Direct login to any service. The user gives an export file.
- Photos, maps, music and location history
- Sending or replying to messages
- Cloud sync, accounts and telemetry

### Difference from Timelinize

[Timelinize](https://github.com/timelinize/timelinize) is the main competitor. It has more than 3,700 stars and it already imports WhatsApp, Telegram and Instagram. Tin Trunk must stay narrow to have a reason to exist.

|  | Timelinize | Tin Trunk |
| --- | --- | --- |
| Goal | A full timeline of your life | Find one message |
| Data | Photos, location, contacts, social media, chats | Chats only |
| Hinglish spelling search | Not listed in its README | Main feature |
| Language | Go | Python |
| Licence | AGPL-3.0 | MIT |
| Upgrade | Its README says to expect to recreate timelines | Migrations from v0.1 |

Do not copy code from Timelinize. Its AGPL licence does not fit an MIT project.

## Architecture

Two paths share one database. The import path adds messages. The search path reads them. Contributors extend the importer and the language folding.

```mermaid
flowchart TB
    A[Export file<br/>ZIP or folder] --> B[Importer<br/>one message at a time]
    B --> C[Language folding<br/>one key for many spellings]
    C --> D[Duplicate check<br/>write in batches]
    D --> S[(One SQLite file)]
    U[Command line or web page] --> Q[Fold the search words]
    Q --> T[Search and rank<br/>exact matches first]
    S --> T
```

## Importer contract

Each service is one Python module with one class. A contributor writes the parser and nothing else.

```python
@dataclass(frozen=True, slots=True)
class Message:
    chat: str
    sender: str
    sent_at: datetime
    body: str
    source_id: str | None = None  # the service's own ID, if it has one
    reply_to: str | None = None
    attachment: str | None = None  # path inside the export


class Importer(Protocol):
    name: str

    def detect(self, export: Export) -> bool: ...

    def read(self, export: Export) -> Iterator[Message]: ...
```

- `Export` hides the difference between a ZIP file and a folder. It gives `names()` and `open(name)`.
- `read` yields one message at a time. It never returns a full list, so memory use stays low.
- `sent_at` can have no time zone. The core then uses the zone that the user selects at import.
- The core does the database writes, the duplicate check and the search index.

## Language folding

A folder turns text into one search key. “milte”, “milthe” and "मिलते" all become `milte`. Each language is one small file with a table of rules and a list of test pairs.

This is a good first task for a person who knows the language and is new to code.

### Ranking

The search key finds many spellings, but it also joins different words. In a prototype, “kam” (less) and “kaam” (work) got the same key. Search results therefore have three levels:

1. The exact word
2. A word with the same key and a spelling difference of one letter
3. All other words with the same key

The page shows level 1 first and puts levels 2 and 3 under the heading “Other spellings”. The user can turn them off with `--exact`.

Each language file has two test lists: pairs that must match, and pairs of different words. The second list measures wrong results. It does not have to be empty, but a PR must not make it longer without a reason.

## Data model

One SQLite file holds everything. The user can copy it, back it up or delete it.

| Table | Holds |
| --- | --- |
| `imports` | File name, file hash, importer, date, message count |
| `people` | One row for each person |
| `aliases` | Names and numbers that point to a person |
| `chats` | App, title, group or direct |
| `messages` | Chat, person, time, text, search key, fingerprint |
| `messages_fts` | FTS5 index on the text |
| `keys_fts` | FTS5 index on the search key |

### Duplicate check

If the service gives a message ID, the fingerprint is the app plus that ID.

WhatsApp text exports have no message ID, and many show time only to the minute. A person can send “ok” two times in one minute. The fingerprint is therefore a hash of these parts:

- App, chat, sender, time and text
- A counter for identical messages in the same minute

A `UNIQUE` index on the fingerprint makes a second import safe.

## Importers

The maintainers build WhatsApp and Instagram as examples. Check each format against a new export before you write the parser, because services change them without notice.

| Service | Export | Main trap | Level | Release |
| --- | --- | --- | --- | --- |
| WhatsApp | Text file | The date format depends on the phone’s region. One message can use many lines. | Medium | v0.1 |
| Telegram | One JSON file | The file can be too large to load at once | Medium | Contributor |
| Instagram | JSON files | [Non-English text has broken encoding](https://docs.rs/crate/chatpack/latest/source/docs/EXPORT_GUIDE.md) | Medium | v0.1 |
| Discord | Data package | It holds only the user’s own messages | Easy | Contributor |
| Slack | JSON, one file per day | User IDs must be changed to names | Easy | Contributor |
| Messenger | JSON files | Same encoding problem as Instagram | Easy | Contributor |
| SMS (Android) | XML from a backup app | Large attachments sit inside the XML | Easy | Contributor |
| Google Chat | JSON in Google Takeout | Dates are text in the account language | Medium | Contributor |
| Email | mbox file | Quoted replies repeat old text | Hard | Contributor |
| Signal | Encrypted backup | The tool must decrypt it with the user’s key | Hard | Later |

## Privacy and safety rules

This database holds the private messages of the user and of other people. Each rule gets a test.

1. **No network.** The program makes no outgoing connection. A test blocks sockets and runs a full import and search.
2. **Local web page only.** The server listens on `127.0.0.1`, checks the `Host` header and needs a session token.
3. **Show message text as text.** The page never puts a message into HTML without escaping. A message can contain a script.
4. **Do not trust the ZIP.** Limit the unpacked size and the file count. Refuse paths that leave the target folder.
5. **Private file permissions.** Only the user’s own account can read the database file.
6. **No message text in logs.** Errors show the file and line number only.
7. **Synthetic test data only.** `trunkgen` makes fake chats. CI refuses a fixture that has no `trunkgen` header.
8. **Real delete.** `tintrunk forget` removes a chat or person, clears the indexes and compacts the file.

**Known limit:** the database is not encrypted in v0.1. A person or program with access to the user’s account can read it. Full-disk encryption protects a lost laptop.

## Performance

SQLite is fast enough for this project. A test on 26 December 2026 used 1 million fake messages of 8 words each, on a two-core cloud machine.

| Index type | Store and index | Database size | Median search | Slowest 5% start at |
| --- | --- | --- | --- | --- |
| `unicode61` (full words) | 2.2 s | 102 MB | 0.11 ms | 0.16 ms |
| `trigram` (parts of words) | 6.0 s | 209 MB | 2.27 ms | 9.75 ms |

The test had no parsing, no duplicate check and only one index, so a real import takes longer. Start with `unicode61`. Add `trigram` later as an option for people who need to search parts of words.

Targets for v0.1. The measured numbers are in [`benchmarks.md`](benchmarks.md).

| Test | Target |
| --- | --- |
| Import 1 million messages, full path | Under 60 seconds |
| Peak memory during an import | Under 200 MB |
| Search with filters on 1 million messages | Under 50 ms |
| Second import with no new messages | Under 20 seconds |

Optimisation work for contributors:

- Stream large JSON files
- Run the parser and the database writer in parallel
- Cache folded words, because chats repeat the same words
- Skip a file when its hash is already in `imports`
- Reduce the size of the indexes

CI runs a benchmark on fake data. Each optimisation PR must show the numbers before and after.

## Repo layout and commands

The layout and tools follow Ephemeral Clipboard: `src` folder, pytest, ruff and strict mypy.

```text
Tin-Trunk/
  src/tintrunk/
    cli.py
    export.py           ZIP or folder, with safety limits
    pipeline.py         import, duplicate check, batches
    store.py            SQLite tables and migrations
    search.py           query, filters, ranking
    importers/          whatsapp.py  instagram.py
    folding/            hindi.py  kannada.py  hinglish.py
    web/                local server and page
  tests/
  tools/trunkgen.py     makes fake chats
  bench/
  docs/
    add-an-importer.md
    add-a-language.md
    threat-model.md
```

| Command | What it does |
| --- | --- |
| `tintrunk add WhatsApp-Chat.zip` | Import an export |
| `tintrunk find "kal milte"` | Search all chats |
| `tintrunk find "rent" --from Asha --after 2025-01-01` | Search with filters |
| `tintrunk open` | Start the web page in the browser |
| `tintrunk list` | Show the imported chats |
| `tintrunk forget <chat>` | Delete a chat from the database |
| `tintrunk importers` | List the supported services |

## Build plan

The stages have no dates.

| Stage | Work | Done when |
| --- | --- | --- |
| 1 | Database, pipeline, WhatsApp importer, `trunkgen` | A second import adds no duplicates |
| 2 | Instagram importer, search filters, benchmark | The memory target passes in CI |
| 3 | Hindi, Kannada and Hinglish folding, web page | The spelling test pairs pass |
| 4 | Two contributor guides, threat model, open the issues | A new person adds an importer with the guide alone |
| Later | Release workflow and the first release | Contributors have added the first importers |

## First issues

The full text of each issue is in the GitHub issues.

| Issue | Area | Level |
| --- | --- | --- |
| Add folding for Marathi | Language | Easy |
| Add folding for Tamil | Language | Easy |
| Add folding for Telugu | Language | Easy |
| Add 50 Hinglish test pairs | Language | Easy |
| Add the Discord importer | Importer | Easy |
| Add the Slack importer | Importer | Easy |
| Add the Messenger importer | Importer | Easy |
| Add the SMS importer | Importer | Easy |
| Add a WhatsApp date format for one more region | Importer | Easy |
| Export search results to CSV | CLI | Easy |
| Add the Google Chat importer | Importer | Medium |
| Merge two people into one | Data | Medium |
| Show the messages before and after a result | Web page | Medium |
| Add keyboard shortcuts to the web page | Web page | Medium |
| Cache folded words and show the benchmark | Speed | Medium |
| Run the parser and the writer in parallel | Speed | Medium |
| Add optional part-of-word search | Search | Medium |
| Add the mbox email importer | Importer | Hard |

## Decisions

Settled on 26 December 2026.

| Topic | Decision | Reason |
| --- | --- | --- |
| Name | Tin Trunk. The command is `tintrunk`. | “Attic” is already a [backup tool](https://github.com/jborg/attic) and a [Nix cache](https://github.com/zhaofengli/attic) |
| Scope | Chats only | Timelinize already covers the wide version |
| Folding strength | Strong key, with three ranking levels | The strong key matched 7 of 7 spelling groups. It also joined 10 of 11 pairs of different words, so ranking must separate them. |
| Database encryption | Optional in v0.2, with [sqlcipher3](https://pypi.org/project/sqlcipher3/) | It has ready builds for Windows and Linux and a permissive licence. v0.1 stays simple and uses normal SQLite. |

Added while v0.1 was built, on 26 December 2026.

| Topic | Decision | Reason |
| --- | --- | --- |
| Size of v0.1 | The maintainers build only what the open issues need as a base | Contributors do the rest |
| Telegram | It is an open issue and not a part of v0.1 | No other issue needs it |
| Release workflow | It comes later | There is nothing to release before the first contributions |
| WhatsApp dates | v0.1 reads dates with slashes and the day first. Other dates give an error with the line number. | A wrong guess gives wrong dates. More formats are an open issue. |
| Person of a message | `messages` points to `aliases`, and `aliases` points to `people` | A merge of two people then changes one row and can be undone |
| Same name in two apps | They stay two people. The filter `--from` finds both. | A wrong automatic merge is worse than a missing one |
| Group or direct chat | The table `chats` does not store it | The importer contract does not give it, and nothing uses it |
| Keys of a word | A word can have more than one key, if a language has its own rules | Tamil can join k and g without a change for other languages |
| Database option | `--home` chooses the folder of the database, not the file | The tool can lock the whole folder, with the temporary files of SQLite |
| New languages and old messages | A new rule or language does not change messages that are already in the database. This needs a solution before the first release. | The search key is written at import, and a second import skips known messages |
| Time zone option | `--tz` takes an offset such as `+05:30` | Python on Windows has no list of time zone names, and a dependency only for this is not worth it |

If the user forgets the password of an encrypted database, nobody can open it. The user must then import the exports again. The setup page must say this.