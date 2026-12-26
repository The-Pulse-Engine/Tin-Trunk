# Threat model

This page says what Tin Trunk protects, how each promise is tested, and what the tool cannot do.

## What it protects

The database holds the private messages of the user and of other people. They did not agree to share them with anybody else. Exports can also contain text that another person wrote to attack the reader.

## Safety rules and tests

All tests are in `tests/test_safety.py`, if the table does not name another file.

| # | Rule | How | Tests |
| --- | --- | --- | --- |
| 1 | No network | The program has no code that opens a connection to another computer | `test_no_network` |
| 2 | Local web page only | The server listens on `127.0.0.1`. It checks `Host`, `Origin` and a session token. | `test_web_page_is_local` |
| 3 | Message text is text | The page uses only `textContent`. A strict Content Security Policy blocks other scripts. The terminal output has no control characters. | `test_message_is_never_html`, `test_message_cannot_control_the_terminal` |
| 4 | Do not trust the ZIP | Limits for the file count, the unpacked size, a line and a JSON file. The tool refuses paths that leave the folder, and it never unpacks files to the disk. | `test_zip_path`, `test_zip_limits` |
| 5 | Private file permissions | The folder of the database is locked for other accounts before the file exists | `test_database_is_private`, `test_folder_with_other_files_is_refused` |
| 6 | No message text in errors and logs | An error has the file and the line. The web server logs nothing. | `test_error_has_no_message_text`, `test_server_logs_nothing`, and `test_error_leaves_no_half_import` in `test_pipeline.py` |
| 7 | Synthetic test data only | `trunkgen` makes all chats. A test refuses every other file. | `test_only_generated_test_files` |
| 8 | Real delete | `forget` deletes the messages, makes the indexes again and writes the file again | `test_forget_leaves_nothing`, `test_forget_asks_first` |

## Known limits

- **The database is not encrypted.** A person or program with access to your account can read it. Full-disk encryption protects a lost laptop.
- **Administrators.** An administrator of the computer can read every file.
- **The export file.** It stays where you saved it, with all messages. Delete it yourself after the import.
- **Deleted data on the disk.** `forget` removes the text from the database file. Old copies can stay in a backup or in free space on the disk. While it works, SQLite uses a temporary file in the temporary folder of your account and then deletes it.
- **Email import.** While resolving threads, SQLite can write email text to a temporary file on disk. The staging database is deleted on close, but old copies can remain in free space or backups.
- **Names in errors.** An error shows the name of the export file, and WhatsApp puts the name of the chat in it.
- **The link of the web page.** It contains the session token. Other programs of your account can see it while the browser starts.
- **Names after `forget --person`.** If the chat still has messages of another person, the name of the chat and of the export file stay. Use `tintrunk forget <chat>` to remove them.
- **Same names.** In one app, two people or two chats with the same name become one. If somebody changes a name, a new export adds that person's messages again.
- **Wrong date order.** The WhatsApp importer reads dates with the day first. An export with the month first gives an error at the first day after 12. If the file has no such day, the dates are wrong.

## Out of scope

- Malware or other programs that run as your user account
- Attacks that need your unlocked computer
- Mistakes in the browser, in Python or in the operating system

To report a problem with a rule on this page, read [`SECURITY.md`](../SECURITY.md).
