"""One export from a chat app: a ZIP file, a folder or a single file."""

import json
import os
import re
import zipfile
from collections import Counter
from collections.abc import Iterator
from io import BufferedReader, RawIOBase
from pathlib import Path
from typing import IO, Any

from tintrunk.errors import TinTrunkError

MAX_FILES = 200_000
MAX_READ = 20 << 30  # unpacked bytes that one import can read
MAX_LINE = 1 << 20
MAX_JSON = 32 << 20


class _Counted(RawIOBase):
    """Counts the bytes that are read, because a small ZIP can unpack to a very large file."""

    def __init__(self, file: IO[bytes], export: "Export") -> None:
        self._file, self._export = file, export

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int:
        data = self._file.read(len(buffer))
        self._export.bytes_read += len(data)
        if self._export.bytes_read > MAX_READ:
            raise self._export.error("the export is too large when it is unpacked")
        buffer[: len(data)] = data
        return len(data)

    def close(self) -> None:
        self._file.close()
        super().close()


class Export:
    """Gives an importer the files of an export. An importer never opens a path itself."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.name = path.name
        self.bytes_read = 0
        self.notes: list[str] = []  # sentences for the summary after the import
        self.skipped: Counter[str] = Counter()  # what the importer left out, for the summary
        self._where = path.name
        self._zip: zipfile.ZipFile | None = None
        if path.is_dir():
            self._names = _folder(path)
        elif path.is_file() and path.suffix.lower() == ".zip":
            try:
                self._zip = zipfile.ZipFile(path)
            except zipfile.BadZipFile:
                raise self.error("the ZIP file is damaged") from None
            self._names = [i.filename for i in self._zip.infolist() if not i.is_dir()]
        elif path.is_file():
            self._names = [path.name]
        else:
            raise TinTrunkError(f"{path} does not exist")
        if len(self._names) > MAX_FILES:
            raise self.error(f"the export has more than {MAX_FILES} files")
        if any(_unsafe(n) for n in self._names):
            raise self.error("the ZIP has a file path that leaves its folder")

    def __enter__(self) -> "Export":
        return self

    def __exit__(self, *_: object) -> None:
        if self._zip:
            self._zip.close()

    def names(self) -> list[str]:
        """The path of each file, with / between folders."""
        return self._names

    def open(self, name: str) -> IO[bytes]:
        """Open one file for reading."""
        self._where = name
        if name not in self._names:
            raise self.error("the file is not in the export")
        if self._zip:
            if self._zip.getinfo(name).flag_bits & 1:
                raise self.error("the ZIP has a password, unpack it first")
            file = self._zip.open(name)
        else:
            path = self.path / name if self.path.is_dir() else self.path
            file = path.open("rb")
        return BufferedReader(_Counted(file, self))

    def lines(self, name: str) -> Iterator[tuple[int, str]]:
        """Each line of a UTF-8 text file with its number, without the line end."""
        with self.open(name) as file:
            number = 0
            while raw := file.readline(MAX_LINE + 1):
                number += 1
                self._where = f"{name}, line {number}"
                if len(raw) > MAX_LINE:
                    raise self.error("the line is too long")
                text = raw.decode("utf-8-sig" if number == 1 else "utf-8", "replace")
                yield number, text.rstrip("\r\n")

    def json(self, name: str) -> Any:
        """One small JSON file. Do not use this for a file that holds many chats."""
        with self.open(name) as file:
            data = file.read(MAX_JSON + 1)
        if len(data) > MAX_JSON:
            raise self.error("the JSON file is too large to load at once")
        return json.loads(data)

    def error(self, problem: str) -> TinTrunkError:
        """An error with the file and line. Never put the text of a message in `problem`."""
        return TinTrunkError(f"{self._where}: {problem}")


def _folder(root: Path) -> list[str]:
    names = []
    for folder, _, files in os.walk(root):  # does not follow links to other folders
        for file in files:
            path = Path(folder, file)
            if not path.is_symlink():
                names.append(path.relative_to(root).as_posix())
    return sorted(names)


def _unsafe(name: str) -> bool:
    parts = name.replace("\\", "/").split("/")
    return ".." in parts or parts[0] == "" or re.match(r"[A-Za-z]:", name) is not None
