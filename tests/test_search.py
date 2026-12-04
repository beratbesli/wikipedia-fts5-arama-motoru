import sqlite3
from pathlib import Path

from wikipedia_fts5 import arama_terimlerini_ayikla, cli, esnek_arama, wiki_metni_sadelestir


def database() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE VIRTUAL TABLE makaleler USING fts5("
        "satir_id UNINDEXED, baslik, metin, tokenize='unicode61 remove_diacritics 0')"
    )
    rows = [
        (1, "İstanbul", "İstanbul, Türkiye'nin en kalabalık şehridir. Tarihi ve kültürel mirasıyla tanınır. " * 3),
        (2, "Ankara", "Ankara, Türkiye'nin başkenti ve İç Anadolu Bölgesi'ndeki önemli bir şehirdir. " * 4),
        (3, "İstanbul Boğazı", "İstanbul Boğazı, Karadeniz ile Marmara Denizi'ni birbirine bağlayan su yoludur. " * 4),
    ]
    connection.executemany("INSERT INTO makaleler VALUES (?, ?, ?)", rows)
    return connection


def test_turkish_normalization_and_stop_words() -> None:
    assert arama_terimlerini_ayikla("İSTANBUL ve istanbul") == ["İSTANBUL"]
    assert arama_terimlerini_ayikla("ve ile için") == []


def test_exact_title_is_ranked_first() -> None:
    connection = database()
    try:
        results = esnek_arama(connection, "İstanbul", limit=3)
    finally:
        connection.close()
    assert results
    assert results[0]["baslik"] == "İstanbul"


def test_prefix_search_and_invalid_database() -> None:
    connection = database()
    try:
        results = esnek_arama(connection, "İstanb", limit=3, on_ek_eslesmesi=True)
    finally:
        connection.close()
    assert {result["baslik"] for result in results} >= {"İstanbul"}
    invalid = sqlite3.connect(":memory:")
    try:
        assert esnek_arama(invalid, "İstanbul") == []
    finally:
        invalid.close()


def test_html_comments_with_bang_end_tag_are_removed() -> None:
    cleaned = wiki_metni_sadelestir("Önce <!-- gizli --!> sonra")
    assert cleaned == "Önce sonra"


def test_search_does_not_transfer_entire_large_articles() -> None:
    connection = database()
    connection.execute(
        "INSERT INTO makaleler VALUES (?, ?, ?)",
        (4, "İstanbul Tarihi", "İstanbul tarihi ve kültürü çok zengindir. " * 3000),
    )

    class LimitedCursor:
        def __init__(self, inner):
            self.inner = inner

        def execute(self, *args):
            self.inner.execute(*args)

        def fetchall(self):
            rows = self.inner.fetchall()
            assert all(len(row[1]) <= 32000 for row in rows)
            return rows

    class LimitedConnection:
        def cursor(self):
            return LimitedCursor(connection.cursor())

    try:
        assert esnek_arama(LimitedConnection(), "İstanbul", limit=4)
    finally:
        connection.close()


def test_cli_returns_exit_code_2_when_build_fails(tmp_path: Path) -> None:
    exit_code = cli.main(
        [
            "--database",
            str(tmp_path / "missing.db"),
            "--source",
            str(tmp_path / "missing.txt"),
            "İstanbul",
        ]
    )
    assert exit_code == 2
