"""Measure the import and the search on fake messages.

    python bench/bench.py --messages 1000000

It uses a temporary folder and deletes it at the end.
"""

import argparse
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))

import trunkgen

from tintrunk import pipeline, store, substring
from tintrunk.search import Filters, search

MEMORY_TARGET = 200  # MB


def peak_mb() -> float:
    """The most memory that this process used."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                (f"n{i}", ctypes.c_size_t) for i in range(8)
            ]

        counters = Counters(cb=ctypes.sizeof(Counters))
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.K32GetProcessMemoryInfo.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(Counters),
            wintypes.DWORD,
        ]
        kernel.K32GetProcessMemoryInfo(
            kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb
        )
        return float(counters.n0) / 2**20
    import resource

    used = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return used / (2**20 if sys.platform == "darwin" else 2**10)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--messages", type=int, default=100_000)
    parser.add_argument("--substring", action="store_true", help="enable part-of-word search")
    args = parser.parse_args()
    count = args.messages
    with tempfile.TemporaryDirectory() as folder:
        export = Path(folder, "WhatsApp Chat with Bench.txt")
        with export.open("w", encoding="utf-8", newline="\n") as file:
            file.writelines(map(trunkgen.whatsapp_line, trunkgen.many(count)))
        con = store.connect(Path(folder, "home"))
        if args.substring:
            substring.enable(con)

        start = time.perf_counter()
        first = pipeline.add(con, export)
        print(f"import            {time.perf_counter() - start:8.1f} s   {first.added} messages")
        start = time.perf_counter()
        second = pipeline.add(con, export)
        print(f"second import     {time.perf_counter() - start:8.1f} s   {second.added} new")
        memory = peak_mb()
        print(f"peak memory       {memory:8.0f} MB")
        print(
            f"database          {Path(folder, 'home', store.FILE).stat().st_size / 2**20:8.0f} MB"
        )

        words = [text.split()[0] for _, _, text in trunkgen.many(200, seed=2)]
        for name, filters in (("search", Filters()), ("search + filter", Filters("Person 7"))):
            times = []
            for word in words:
                start = time.perf_counter()
                search(con, word, filters)
                times.append((time.perf_counter() - start) * 1000)
            times.sort()
            print(
                f"{name:17} {times[len(times) // 2]:8.1f} ms median,"
                f" {times[int(len(times) * 0.95)]:.1f} ms slowest 5%, {times[-1]:.1f} ms worst"
            )
        con.close()
    if first.added != count or second.added or memory > MEMORY_TARGET:
        print("a target is missed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
