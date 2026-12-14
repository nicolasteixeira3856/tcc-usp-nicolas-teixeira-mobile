"""Corruption and unit-boundary checks for the offline APK analysis."""
from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path

from analyze_apk_0017 import analyze_size, comparison, tree_value, validate_inventory
from audit_apk_composition_v2 import inspect_apk
import zipfile


class ApkAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.temp.name) / "example.zip"
        with zipfile.ZipFile(cls.path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("classes.dex", b"dex" * 200)
            archive.writestr("assets/flutter_assets/a.txt", b"asset" * 100)
        cls.inventory = inspect_apk(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_should_reconcile_real_zip_payload_separately_from_container(self):
        validate_inventory(self.inventory)
        rows = comparison(self.inventory, self.inventory)
        self.assertEqual(sum(r["single_compressed_bytes"] for r in rows), self.path.stat().st_size)
        self.assertEqual(sum(r["delta_compressed_bytes"] for r in rows), 0)
        self.assertTrue(any(r["single_uncompressed_bytes"] is None for r in rows))
        self.assertTrue(any(r["single_uncompressed_bytes"] is not None and
                            r["single_uncompressed_bytes"] > r["single_compressed_bytes"] for r in rows))

    def test_should_reject_duplicate_entry_names(self):
        bad = copy.deepcopy(self.inventory)
        bad["entries"].append(copy.deepcopy(bad["entries"][0]))
        with self.assertRaisesRegex(ValueError, "Duplicate entry"):
            validate_inventory(bad)

    def test_should_reject_changed_category_despite_unchanged_total(self):
        bad = copy.deepcopy(self.inventory)
        bad["entries"][0]["category"] = "flutter_engine"
        with self.assertRaisesRegex(ValueError, "Category mismatch"):
            validate_inventory(bad)

    def test_should_reject_tampered_category_subtotal(self):
        bad = copy.deepcopy(self.inventory)
        bad["categories"]["android_dex"]["compressed_bytes"] += 1
        with self.assertRaisesRegex(ValueError, "Category totals mismatch"):
            validate_inventory(bad)

    def test_should_reject_unreconciled_container_bytes(self):
        bad = copy.deepcopy(self.inventory)
        bad["container_sections"]["local_header_bytes"] += 1
        with self.assertRaisesRegex(ValueError, "Container reconciliation"):
            validate_inventory(bad)

    def test_should_count_explicit_parent_without_double_counting_children(self):
        node = {"value": 10, "children": [{"value": 7}, {"value": 2}]}
        self.assertEqual(tree_value(node), 10)
        self.assertEqual(tree_value({"children": [node, {"value": 3}]}), 13)

    def test_should_reject_negative_tree_sizes(self):
        with self.assertRaisesRegex(ValueError, "Invalid tree"):
            tree_value({"children": [{"value": -1}]})

    def diagnostic_fixture(self):
        aot = {"n": "libapp.so (Dart AOT)", "value": 100,
               "children": [{"n": "package:tcc_example", "value": 35},
                            {"n": "@shared", "children": [{"value": 25}]}]}
        aggregate = {"type": "apk", "n": "Root", "value": 0,
                     "children": [{"n": "lib", "value": 100,
                                   "children": [{"n": "arm64-v8a", "children": [aot]}]}]}
        inv = {"container_sections": {"compressed_payload_bytes": 100},
               "entries": [{"name": "lib/arm64-v8a/libapp.so", "uncompressed_bytes": 100,
                            "compressed_bytes": 100}]}
        return aggregate, inv, aot

    def test_should_expose_unattributed_aot_residual_without_inventing_ownership(self):
        aggregate, inv, _ = self.diagnostic_fixture()
        summary, rows = analyze_size(aggregate, inv, "single_package")
        self.assertEqual(summary["aot_file_bytes"], 100)
        self.assertEqual(summary["attributed_bytes"], 60)
        self.assertEqual(summary["unattributed_residual_bytes"], 40)
        self.assertEqual(summary["own_attributed_bytes"], 35)
        self.assertEqual(len(rows), 2)

    def test_should_reject_aot_attribution_larger_than_file(self):
        aggregate, inv, aot = self.diagnostic_fixture()
        aot["children"].append({"n": "excess", "value": 50})
        with self.assertRaisesRegex(ValueError, "Attributed AOT exceeds file"):
            analyze_size(aggregate, inv, "single_package")

    def test_should_reject_diagnostic_abi_substitution(self):
        aggregate, inv, _ = self.diagnostic_fixture()
        aggregate["children"][0]["children"][0]["n"] = "x86_64"
        with self.assertRaisesRegex(ValueError, "Diagnostic ABI mismatch"):
            analyze_size(aggregate, inv, "single_package")


if __name__ == "__main__":
    unittest.main(verbosity=2)
