"""The registry of feature wordings: its normalisation, its digests and its targets."""

import hashlib
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pyarrow as pa
from pyiceberg.catalog.sql import SqlCatalog

from src.contracts import landing_v3_columns
from src.silver.feature_patterns import (
    LABEL_TARGETS,
    SOURCE_PATTERNS_FILE,
    SYNTHETIC_FURNISHING_VALUES,
    SYNTHETIC_PATTERNS,
    UNREAD,
    read_source_patterns,
    register_feature_registry,
    registry_rows,
)
from src.silver.rebuild import listing_quality, local_commits, process_landing
from src.synthetic.landing import generate_landing_v3
from tests.test_silver_listing_quality import listing


def sha256(pattern: str) -> str:
    return hashlib.sha256(pattern.encode("utf-8")).hexdigest()


def source_rows() -> list[dict]:
    """The registry without the invented wordings."""
    invented = {sha256(pattern) for pattern in SYNTHETIC_PATTERNS}
    return [row for row in registry_rows().to_pylist() if row["pattern_sha256"] not in invented]


def wording(connection: duckdb.DuckDBPyConnection, feature: str) -> str:
    return connection.execute("SELECT feature_wording(?)", [feature]).fetchone()[0]


class FeatureWordingTest(unittest.TestCase):
    def setUp(self) -> None:
        self.connection = duckdb.connect()
        register_feature_registry(self.connection)

    def test_features_that_differ_only_in_a_number_share_a_wording(self) -> None:
        self.assertEqual(
            wording(self.connection, "80 m² de muestra, 72 m² de ensayo"),
            wording(self.connection, "125 m² de muestra, 110 m² de ensayo"),
        )
        self.assertEqual(
            wording(self.connection, "80 m² de muestra, 72 m² de ensayo"),
            "# m² de muestra, # m² de ensayo",
        )

    def test_a_decimal_number_is_one_number(self) -> None:
        self.assertEqual(wording(self.connection, "Gasto de 12,5 kWh/m²"), "gasto de # kwh/m²")
        self.assertEqual(wording(self.connection, "Gasto de 1.250,75 kWh/m²"), "gasto de # kwh/m²")

    def test_a_wording_is_trimmed_and_lower_cased(self) -> None:
        self.assertEqual(
            wording(self.connection, "  Muestra Con Ascensor "), "muestra con ascensor"
        )


# The source's rows as sorted "digest|target|label_value" lines, hashed: a refactoring that moves
# the registry must not change what a wording means.
SOURCE_ROWS_SHA256 = "661bde308854d7416ea46a5b6c498b3e9583721e683f6c9f19877af8c067dfef"


class RegistryRowsTest(unittest.TestCase):
    def test_the_source_rows_are_the_pinned_ones(self) -> None:
        lines = sorted(
            f"{row['pattern_sha256']}|{row['target']}|{row['label_value'] or ''}"
            for row in source_rows()
        )

        self.assertEqual(
            hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest(), SOURCE_ROWS_SHA256
        )

    def test_the_registry_has_the_documented_columns(self) -> None:
        self.assertEqual(
            list(registry_rows().schema.names), ["pattern_sha256", "target", "label_value"]
        )

    def test_every_target_is_a_detail_column_a_label_or_unread(self) -> None:
        detail_columns = {name for name, _ in landing_v3_columns()["listing_detail"]}
        allowed = detail_columns | set(LABEL_TARGETS) | {UNREAD}
        targets = {row["target"] for row in registry_rows().to_pylist()}
        self.assertEqual(targets - allowed, set())

    def test_exactly_the_furnishing_wordings_carry_a_label_value(self) -> None:
        for rows in (source_rows(), registry_rows().to_pylist()):
            furnishing = [row for row in rows if row["target"] == "furnishing"]
            self.assertEqual(
                {row["label_value"] for row in furnishing},
                {"furnished", "kitchen_only", "unfurnished"},
            )
            self.assertEqual([row for row in rows if row["label_value"] is not None], furnishing)

    def test_duckdb_hashes_a_non_ascii_wording_like_the_registry(self) -> None:
        connection = duckdb.connect()
        register_feature_registry(connection)
        pattern = "muestra con balcón"
        self.assertIn(pattern, SYNTHETIC_PATTERNS)
        found = connection.execute(
            "SELECT target FROM feature_registry WHERE pattern_sha256 = sha256(?)", [pattern]
        ).fetchall()
        self.assertEqual(found, [(SYNTHETIC_PATTERNS[pattern],)])


class SourcePatternsFileTest(unittest.TestCase):
    HEADER = "pattern_sha256,target,label_value,meaning"
    DIGEST = sha256("muestra con balcón")

    def read(self, *lines: str) -> list[dict]:
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "patterns.csv"
        path.write_text("\n".join([self.HEADER, *lines]) + "\n", encoding="utf-8")
        return read_source_patterns(path)

    def test_the_file_is_sorted_and_explains_exactly_the_unread_wordings(self) -> None:
        rows = read_source_patterns(SOURCE_PATTERNS_FILE)
        digests = [row["pattern_sha256"] for row in rows]

        self.assertEqual(digests, sorted(digests))
        self.assertEqual(
            [row for row in rows if row["meaning"]],
            [row for row in rows if row["target"] == UNREAD],
        )

    def test_a_row_is_read_with_an_empty_label_value_as_none(self) -> None:
        self.assertEqual(
            self.read(f"{self.DIGEST},rooms,,"),
            [
                {
                    "pattern_sha256": self.DIGEST,
                    "target": "rooms",
                    "label_value": None,
                    "meaning": None,
                }
            ],
        )

    def test_a_bad_line_is_refused_by_its_number(self) -> None:
        good = f"{self.DIGEST},rooms,,"
        cases = {
            "a wording in clear": "muestra con balcón,rooms,,",
            "an upper-case digest": f"{self.DIGEST.upper()},rooms,,",
            "an unknown target": f"{sha256('otra muestra')},asking_price,,",
            "a duplicate": good,
            "a missing field": f"{sha256('otra muestra')},rooms",
        }
        for name, line in cases.items():
            with self.subTest(name), self.assertRaisesRegex(ValueError, "patterns.csv:3"):
                self.read(good, line)


class SyntheticPatternsTest(unittest.TestCase):
    def test_they_cover_every_kind_of_target(self) -> None:
        detail_columns = {name for name, _ in landing_v3_columns()["listing_detail"]}
        targets = set(SYNTHETIC_PATTERNS.values())

        self.assertLessEqual({*LABEL_TARGETS, UNREAD}, targets)
        self.assertTrue(targets & detail_columns)
        self.assertEqual(
            set(SYNTHETIC_FURNISHING_VALUES.values()), {"furnished", "kitchen_only", "unfurnished"}
        )

    def test_every_key_is_its_own_wording(self) -> None:
        connection = self.enterContext(duckdb.connect())
        register_feature_registry(connection)
        for pattern in SYNTHETIC_PATTERNS:
            self.assertEqual(wording(connection, pattern), pattern)

    def test_no_invented_wording_is_a_wording_of_the_source(self) -> None:
        self.assertEqual(len(source_rows()), 100)
        self.assertEqual(len(registry_rows()), 100 + len(SYNTHETIC_PATTERNS))

    def test_the_synthetic_landing_uses_only_invented_wordings(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        generate_landing_v3(root, seed=1)
        connection = self.enterContext(duckdb.connect())
        register_feature_registry(connection)

        found = connection.execute(
            "SELECT DISTINCT feature_wording(unnest(features)) FROM read_parquet(?)",
            [f"{root}/listing_text/**/*.parquet"],
        ).fetchall()

        self.assertEqual(
            {pattern for (pattern,) in found} - set(SYNTHETIC_PATTERNS),
            {"vistas al mar desde # miradores"},
        )


class RegistryInTheSessionTest(unittest.TestCase):
    def assert_registered(self, connection: duckdb.DuckDBPyConnection) -> None:
        self.assertEqual(
            connection.sql("SELECT count(*) FROM feature_registry").fetchone()[0],
            len(registry_rows()),
        )

    def test_a_run_over_the_synthetic_landing_registers_the_registry(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        landing = root / "landing" / "v3"
        landing.mkdir(parents=True)
        generate_landing_v3(landing, seed=1)
        catalog = SqlCatalog("test", uri=f"sqlite:///{root}/catalog.db", warehouse=f"file://{root}")
        connection = self.enterContext(duckdb.connect())

        process_landing(
            connection,
            catalog,
            landing=str(landing),
            mode="backfill",
            list_commits=lambda: local_commits(landing),
            now=lambda: datetime(2026, 10, 8, 6, 0, tzinfo=UTC),
        )

        self.assert_registered(connection)

    def test_a_rule_function_registers_the_registry(self) -> None:
        connection = self.enterContext(duckdb.connect())
        listing_quality(connection, listing())
        self.assert_registered(connection)


if __name__ == "__main__":
    unittest.main()
