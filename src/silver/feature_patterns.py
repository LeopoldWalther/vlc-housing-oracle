"""The registry of feature wordings: which column or label carries what a wording says.

A wording is a feature string of the portal with every number replaced by ``#``, trimmed and
lower-cased (``feature_wording`` in ``sql/feature_wording.sql``). Every wording seen in
``listing_text.features`` belongs here with its target: the ``listing_detail`` column that
carries its meaning, one of ``LABEL_TARGETS``, or ``UNREAD`` when no column carries it yet.

The source's wordings are listed by the SHA-256 of their UTF-8 bytes in ``source_patterns.csv``
and never in clear: the repository is public. To add one, read the rows of ``feature_pattern``
with a null target, check that the wording is the portal's and not typed text, and add
``sha256(pattern)`` with its target, and its meaning in English when the target is ``UNREAD``.
The invented wordings of the synthetic landing and the tests are ``SYNTHETIC_PATTERNS``, in clear.
"""

import csv
import hashlib
import re
from pathlib import Path

import duckdb
import pyarrow as pa

from src.contracts import landing_v3_columns

LABEL_TARGETS = ("is_tenant_occupied", "is_bare_ownership", "furnishing")

# The target of a wording whose meaning no column and no label carries yet.
UNREAD = "unread"

# The wordings of the source: digest, target, label value and, for an unread one, its meaning.
SOURCE_PATTERNS_FILE = Path(__file__).with_name("source_patterns.csv")

# Invented wordings for the synthetic landing and the tests, in clear. No portal prints them, and
# the registry holds them beside the source's, so a synthetic run knows its own wordings.
SYNTHETIC_PATTERNS = {
    "# cuartos de muestra": "rooms",
    "# m² de muestra": "sqm_built",
    "muestra con ascensor": "has_elevator_state",
    "muestra con balcón": "has_balcony_state",
    "muestra con piscina": "has_pool_state",
    "muestra con trastero": "has_storage_room_state",
    "muestra orientada al sur": "orientation",
    "muestra con inquilinos": "is_tenant_occupied",
    "muestra en nuda propiedad": "is_bare_ownership",
    "muestra con muebles y cocina": "furnishing",
    "muestra con cocina y sin muebles": "furnishing",
    "muestra sin cocina ni muebles": "furnishing",
    "muestra con chimenea": UNREAD,
}

SYNTHETIC_FURNISHING_VALUES = {
    "muestra con muebles y cocina": "furnished",
    "muestra con cocina y sin muebles": "kitchen_only",
    "muestra sin cocina ni muebles": "unfurnished",
}

_SHA256 = re.compile(r"[0-9a-f]{64}")
_WORDING_MACRO = Path(__file__).resolve().parent / "sql" / "feature_wording.sql"


def read_source_patterns(path: Path) -> list[dict[str, str | None]]:
    """Read the source's wordings; an empty field is ``None``.

    Raises ``ValueError`` naming the line of a missing field, of a key that is not a lower-case
    SHA-256, such as a wording in clear, of an unknown target and of a repeated digest.
    """
    detail_columns = {name for name, _ in landing_v3_columns()["listing_detail"]}
    targets = detail_columns | {*LABEL_TARGETS, UNREAD}
    rows: list[dict[str, str | None]] = []
    seen: set[str] = set()
    with path.open(encoding="utf-8", newline="") as lines:
        for number, row in enumerate(csv.DictReader(lines), start=2):
            digest = row["pattern_sha256"]
            if None in row or None in row.values():
                raise ValueError(f"{path.name}:{number}: expected four fields")
            if not _SHA256.fullmatch(digest):
                raise ValueError(f"{path.name}:{number}: not a lower-case hex SHA-256 digest")
            if row["target"] not in targets:
                raise ValueError(f"{path.name}:{number}: unknown target {row['target']}")
            if digest in seen:
                raise ValueError(f"{path.name}:{number}: the digest is listed twice")
            seen.add(digest)
            rows.append({name: value or None for name, value in row.items()})
    return rows


def registry_rows() -> pa.Table:
    """One row per registered wording: its digest, its target and its label value.

    ``label_value`` is the furnishing value of a furnishing wording and null for every other row.
    """
    rows = [
        (row["pattern_sha256"], row["target"], row["label_value"])
        for row in read_source_patterns(SOURCE_PATTERNS_FILE)
    ]
    rows += [
        (
            hashlib.sha256(pattern.encode("utf-8")).hexdigest(),
            target,
            SYNTHETIC_FURNISHING_VALUES.get(pattern),
        )
        for pattern, target in SYNTHETIC_PATTERNS.items()
    ]
    return pa.table(
        {
            "pattern_sha256": pa.array([row[0] for row in rows], pa.string()),
            "target": pa.array([row[1] for row in rows], pa.string()),
            "label_value": pa.array([row[2] for row in rows], pa.string()),
        }
    )


def register_feature_registry(connection: duckdb.DuckDBPyConnection) -> None:
    """Define ``feature_wording`` and replace the temporary table ``feature_registry``."""
    connection.execute(_WORDING_MACRO.read_text(encoding="utf-8"))
    connection.register("feature_registry_rows", registry_rows())
    connection.execute(
        "CREATE OR REPLACE TEMP TABLE feature_registry AS FROM feature_registry_rows"
    )
    connection.unregister("feature_registry_rows")
