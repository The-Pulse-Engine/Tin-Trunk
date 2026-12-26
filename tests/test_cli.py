import codecs
import csv
import sqlite3
from pathlib import Path

import trunkgen

from tintrunk import cli, pipeline


def test_csv_preserves_text_and_protects_cells(con: sqlite3.Connection, tmp_path: Path) -> None:
    body = '=rent, "ಕನ್ನಡ"\nहिन्दी'
    export = tmp_path / "export.zip"
    export.write_bytes(
        trunkgen.zipped(trunkgen.whatsapp("Asha", [(trunkgen.START, "@Asha", body)]))
    )
    pipeline.add(con, export)
    path = tmp_path / "results.csv"
    assert cli.main(["--home", str(tmp_path / "home"), "find", "rent", "--csv", str(path)]) == 0
    assert path.read_bytes().startswith(codecs.BOM_UTF8)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        header, row = csv.reader(stream)
    assert header == ["date", "app", "chat", "sender", "text"]
    assert row[1:] == ["whatsapp", "Asha", "'@Asha", "'" + body]


def test_csv_requires_force_to_replace(filled: sqlite3.Connection, tmp_path: Path) -> None:
    path = tmp_path / "results.csv"
    path.write_text("keep", encoding="utf-8")
    args = ["--home", str(tmp_path / "home"), "find", "kal", "--csv", str(path), "--limit", "1"]
    assert cli.main(args) == 1
    assert path.read_text(encoding="utf-8") == "keep"
    assert cli.main([*args, "--force"]) == 0
    with path.open(encoding="utf-8-sig", newline="") as stream:
        assert len(list(csv.reader(stream))) == 2
