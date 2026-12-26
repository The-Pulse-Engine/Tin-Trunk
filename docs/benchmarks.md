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

The import folds every word again each time, also for messages that it already has. There are open issues for a cache and for a parallel import.

The slow searches are for very common words. The search sorts all messages with the word by date.

## Measure it yourself

```sh
python bench/bench.py --messages 200000
```

This takes about one minute. The full test uses `--messages 1000000`. It needs 1 GB of free disk space and deletes its files at the end.

For a speed change, run it before and after, and put both results in the pull request. CI also compares your pull request with `main`. The numbers are in the summary of the `benchmark` job.
