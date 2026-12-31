# Benchmarks

Measured on 26 December 2026 with Python 3.11 on Windows 11, with 1 million fake messages of 8 words. Other programs ran at the same time, so the times can be a little lower on a quiet computer.

Laptop: HP OMEN 16-xd0xxx, AMD Ryzen 7 7840HS, Samsung MZVL81T0 1 TB SSD.

| Test | Target | Result |
| --- | --- | --- |
| Import 1 million messages | Under 60 seconds | **171 seconds, over the target** |
| Import the same file again | Under 20 seconds | **130 seconds, over the target** |
| Peak memory of the program | Under 200 MB | 90 MB |
| Search, half of the searches | Under 50 ms | 2.8 ms |
| Search, slowest 5% start at | Under 50 ms | **113 ms, over the target** |
| Search with a filter, half of the searches | Under 50 ms | 2.5 ms |
| Size of the database | No target | 244 MB |

The table was measured before the folded word cache. The import now caches folded words, so a repeated word skips the folding rules.

The slow searches are for very common words. The search sorts all messages with the word by date.

## A parallel import

The import reads a file, folds the text and writes to SQLite in turn. We compared this with two versions that have two stages, with a queue of at most 4 batches of 5,000 messages between them:

- **Thread:** a second thread reads and folds, and the main thread writes.
- **Process:** a second process reads and folds, and the main process writes.

Measured on 30 December 2026 on the runners of GitHub Actions (4 CPUs), with 200,000 fake messages. Each time is the middle one of three runs, in seconds. The runners have different CPUs, so compare the times only within a line.

| System, Python | CPU | First import: now | Thread | Process | Same file again: now | Thread | Process |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Ubuntu 26.04, 3.11 | AMD EPYC 7763 | 9.4 | 9.5 | 8.8 | 7.6 | 7.7 | 7.7 |
| Ubuntu 26.04, 3.13 | AMD EPYC 7763 | 8.9 | 9.0 | 8.5 | 7.2 | 7.5 | 7.5 |
| Windows Server 2025, 3.11 | AMD EPYC 9V45 | 5.8 | 5.5 | 5.1 | 4.0 | 4.1 | 3.8 |
| Windows Server 2025, 3.13 | Intel Xeon 6973P-C | 9.1 | 9.0 | 8.5 | 6.1 | 6.2 | 6.4 |

**The import stays as it is.** Reading and folding take about 60% to 80% of the first import, and one stage does them alone. Only the insert, about 1 second here, can run at the same time. The search index is built after both. A thread gains nothing clear, because Python threads share one lock. A process saves 0.4 to 0.7 seconds on the first import and nothing clear on the second, and it would need its own handling of errors and Ctrl+C.

To make the import faster, make reading and folding faster first.

## Measure it yourself

```sh
python bench/bench.py --messages 200000
```

This takes about one minute. The full test uses `--messages 1000000`. It needs 1 GB of free disk space and deletes its files at the end.

For a speed change, run it before and after, and put both results in the pull request. CI also compares your pull request with `main`. The numbers are in the summary of the `benchmark` job.
