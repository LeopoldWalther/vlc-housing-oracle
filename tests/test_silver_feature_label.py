"""listing_feature_label: what the portal's features state about a listing."""

import unittest

import duckdb
import pyarrow as pa

from src.silver.rebuild import listing_feature_labels

TEXT_SCHEMA = pa.schema(
    [
        ("source", pa.string()),
        ("source_listing_id", pa.string()),
        ("features", pa.list_(pa.string())),
    ]
)

TENANT = "Muestra con inquilinos"
BARE_OWNERSHIP = "Muestra en nuda propiedad"


def text(listing_id: str, *features: str) -> dict:
    return {"source": "syn", "source_listing_id": listing_id, "features": list(features)}


def labels(*texts: dict) -> dict[str, dict]:
    with duckdb.connect() as connection:
        rows = listing_feature_labels(
            connection, pa.Table.from_pylist(list(texts), schema=TEXT_SCHEMA)
        ).to_pylist()
    return {row["source_listing_id"]: row for row in rows}


class SaleLabelTest(unittest.TestCase):
    def test_the_tenant_wording_makes_a_listing_tenant_occupied(self) -> None:
        row = labels(text("syn-1", "3 cuartos de muestra", TENANT))["syn-1"]

        self.assertEqual((row["is_tenant_occupied"], row["is_bare_ownership"]), (True, False))

    def test_the_bare_ownership_wording_makes_a_listing_bare_ownership(self) -> None:
        row = labels(text("syn-1", BARE_OWNERSHIP))["syn-1"]

        self.assertEqual((row["is_tenant_occupied"], row["is_bare_ownership"]), (False, True))

    def test_a_listing_with_neither_wording_has_false_for_both(self) -> None:
        row = labels(text("syn-1", "3 cuartos de muestra", "Muestra con ascensor"))["syn-1"]

        self.assertEqual((row["is_tenant_occupied"], row["is_bare_ownership"]), (False, False))

    def test_a_listing_without_features_has_a_row_with_false_for_both(self) -> None:
        rows = labels(
            text("syn-1"), {"source": "syn", "source_listing_id": "syn-2", "features": None}
        )

        for listing_id in ("syn-1", "syn-2"):
            with self.subTest(listing=listing_id):
                row = rows[listing_id]
                self.assertEqual(
                    (row["is_tenant_occupied"], row["is_bare_ownership"]), (False, False)
                )

    def test_one_row_per_text_row_in_key_order(self) -> None:
        with duckdb.connect() as connection:
            rows = listing_feature_labels(
                connection,
                pa.Table.from_pylist(
                    [text("syn-2", TENANT, TENANT), text("syn-1"), text("syn-3", BARE_OWNERSHIP)],
                    schema=TEXT_SCHEMA,
                ),
            ).to_pylist()

        self.assertEqual([row["source_listing_id"] for row in rows], ["syn-1", "syn-2", "syn-3"])
        self.assertEqual({row["source"] for row in rows}, {"syn"})
        self.assertEqual({row["transformation_version"] for row in rows}, {"silver-v1"})


class FurnishingTest(unittest.TestCase):
    def test_each_furnishing_wording_gives_its_value(self) -> None:
        rows = labels(
            text("syn-1", "Muestra con muebles y cocina"),
            text("syn-2", "Muestra con cocina y sin muebles"),
            text("syn-3", "Muestra sin cocina ni muebles"),
        )

        self.assertEqual(
            {listing_id: row["furnishing"] for listing_id, row in rows.items()},
            {"syn-1": "furnished", "syn-2": "kitchen_only", "syn-3": "unfurnished"},
        )

    def test_a_listing_without_a_furnishing_wording_has_none(self) -> None:
        rows = labels(text("syn-1", "3 cuartos de muestra", TENANT), text("syn-2"))

        self.assertIsNone(rows["syn-1"]["furnishing"])
        self.assertIsNone(rows["syn-2"]["furnishing"])

    def test_two_wordings_with_different_values_give_none(self) -> None:
        rows = labels(
            text("syn-1", "Muestra con muebles y cocina", "Muestra sin cocina ni muebles"),
            text("syn-2", "Muestra con muebles y cocina", "MUESTRA CON MUEBLES Y COCINA"),
        )

        self.assertIsNone(rows["syn-1"]["furnishing"])
        self.assertEqual(rows["syn-2"]["furnishing"], "furnished")

    def test_the_table_has_the_documented_columns(self) -> None:
        with duckdb.connect() as connection:
            table = listing_feature_labels(
                connection, pa.Table.from_pylist([text("syn-1", TENANT)], schema=TEXT_SCHEMA)
            )

        self.assertEqual(
            [(field.name, field.type) for field in table.schema],
            [
                ("source", pa.string()),
                ("source_listing_id", pa.string()),
                ("is_tenant_occupied", pa.bool_()),
                ("is_bare_ownership", pa.bool_()),
                ("furnishing", pa.string()),
                ("transformation_version", pa.string()),
            ],
        )


if __name__ == "__main__":
    unittest.main()
