from pathlib import Path
import json
import shutil
import tempfile
import unittest

from autoport.plan import PlanError, load_plan
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]


class PlanValidationTests(unittest.TestCase):
    def test_valid_plan(self):
        plan, raw = load_plan(ROOT / "examples/valid_plan.json")
        self.assertEqual(plan.raw["plan_id"], "dense-fixture-001")
        self.assertEqual(len(plan.source_tensors), 2)
        self.assertEqual(len(raw) > 0, True)

    def test_invalid_budget_rejected(self):
        with self.assertRaisesRegex(PlanError, "resource budget exceeded"):
            load_plan(ROOT / "examples/invalid_resource_budget.json")

    def test_invalid_mapping_rejected(self):
        with self.assertRaisesRegex(PlanError, "source disposition coverage mismatch"):
            load_plan(ROOT / "examples/invalid_mapping.json")

    def test_bool_is_not_numeric(self):
        data = json.loads((ROOT / "examples/valid_plan.json").read_text())
        data["resources"]["input_bytes"] = True
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "plan.json"
            p.write_text(json.dumps(data))
            with self.assertRaisesRegex(PlanError, "expected integer"):
                load_plan(p)

    def test_dense_shape_overflow_rejected(self):
        data = json.loads((ROOT / "examples/valid_plan.json").read_text())
        data["source_tensors"][0]["shape"] = [2**64 - 1, 2]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "plan.json"
            p.write_text(json.dumps(data))
            with self.assertRaisesRegex(PlanError, "overflows U64"):
                load_plan(p)

    def test_quantized_kind_fails_closed(self):
        data = json.loads((ROOT / "examples/valid_plan.json").read_text())
        data["source_tensors"][0]["storage_kind"] = "Q4_K"
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "plan.json"
            p.write_text(json.dumps(data))
            with self.assertRaisesRegex(PlanError, "only 'dense' is implemented"):
                load_plan(p)

    def test_route_wrong_type_rejected(self):
        data = json.loads((ROOT / "examples/valid_plan.json").read_text())
        data["route"] = ["B"]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "plan.json"
            p.write_text(json.dumps(data))
            with self.assertRaisesRegex(PlanError, "expected str"):
                load_plan(p)

    def test_duplicate_source_name_rejected(self):
        data = json.loads((ROOT / "examples/valid_plan.json").read_text())
        data["source_tensors"][1]["name"] = data["source_tensors"][0]["name"]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "plan.json"
            p.write_text(json.dumps(data))
            with self.assertRaisesRegex(PlanError, "duplicate source tensor name"):
                load_plan(p)

    def test_overlapping_source_extents_rejected(self):
        data = json.loads((ROOT / "examples/valid_plan.json").read_text())
        data["source_tensors"][1]["offset_bytes"] = 16
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "plan.json"
            p.write_text(json.dumps(data))
            with self.assertRaisesRegex(PlanError, "source tensor extents overlap"):
                load_plan(p)

    def test_copy_shape_mismatch_rejected(self):
        data = json.loads((ROOT / "examples/valid_plan.json").read_text())
        data["target_tensors"][0]["shape"] = [2, 8]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "plan.json"
            p.write_text(json.dumps(data))
            with self.assertRaisesRegex(PlanError, "COPY of layer.0.weight requires identical"):
                load_plan(p)

    def test_required_target_must_be_present(self):
        data = json.loads((ROOT / "examples/valid_plan.json").read_text())
        data["required_target_names"] = ["missing.target"]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "plan.json"
            p.write_text(json.dumps(data))
            with self.assertRaisesRegex(PlanError, "required target not present"):
                load_plan(p)

    def test_json_schema_accepts_structural_fixtures(self):
        schema = json.loads((ROOT / "schemas/migration-plan-v1.schema.json").read_text())
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        for name in ("valid_plan.json", "invalid_mapping.json", "invalid_resource_budget.json"):
            data = json.loads((ROOT / "examples" / name).read_text())
            self.assertEqual(list(validator.iter_errors(data)), [], name)

    def test_json_schema_rejects_empty_inventories_and_boundary_whitespace(self):
        schema = json.loads((ROOT / "schemas/migration-plan-v1.schema.json").read_text())
        validator = Draft202012Validator(schema)
        base = json.loads((ROOT / "examples/valid_plan.json").read_text())
        cases = []
        empty_source = json.loads(json.dumps(base)); empty_source["source_tensors"] = []; cases.append(empty_source)
        empty_target = json.loads(json.dumps(base)); empty_target["target_tensors"] = []; cases.append(empty_target)
        bad_text = json.loads(json.dumps(base)); bad_text["plan_id"] = "  "; cases.append(bad_text)
        for case in cases:
            self.assertTrue(list(validator.iter_errors(case)))
    def test_json_schema_rejects_boundary_whitespace_in_optional_mapping_text(self):
        schema = json.loads((ROOT / "schemas/migration-plan-v1.schema.json").read_text())
        validator = Draft202012Validator(schema)
        base = json.loads((ROOT / "examples/valid_plan.json").read_text())
        bad_reason = json.loads(json.dumps(base))
        bad_reason["mappings"][0]["reason"] = "  "
        bad_target = json.loads(json.dumps(base))
        bad_target["mappings"][0]["target_name"] = " target "
        self.assertTrue(list(validator.iter_errors(bad_reason)))
        self.assertTrue(list(validator.iter_errors(bad_target)))


    def test_zero_dimension_rejected(self):
        data = json.loads((ROOT / "examples/valid_plan.json").read_text())
        data["source_tensors"][0]["shape"] = [0, 16]
        data["source_tensors"][0]["byte_length"] = 0
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "plan.json"
            p.write_text(json.dumps(data))
            with self.assertRaisesRegex(PlanError, "outside positive U64 range"):
                load_plan(p)


    def _load_mutated(self, mutate):
        data = json.loads((ROOT / "examples/valid_plan.json").read_text())
        mutate(data)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "plan.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            return load_plan(p)

    def test_empty_tensor_inventories_rejected(self):
        for field in ("source_tensors", "target_tensors"):
            with self.subTest(field=field), self.assertRaises(PlanError):
                self._load_mutated(lambda d, f=field: d.__setitem__(f, []))

    def test_target_tensors_share_file_address_space(self):
        with self.assertRaisesRegex(PlanError, "share one target file_size_bytes"):
            self._load_mutated(lambda d: d["target_tensors"][1].__setitem__("file_size_bytes", 8192))

    def test_resource_input_covers_source_file(self):
        with self.assertRaisesRegex(PlanError, "input_bytes must cover"):
            self._load_mutated(lambda d: d["resources"].__setitem__("input_bytes", 4095))

    def test_resource_output_covers_target_file(self):
        with self.assertRaisesRegex(PlanError, "output_bytes must cover"):
            self._load_mutated(lambda d: d["resources"].__setitem__("output_bytes", 4095))

    def test_boundary_ascii_whitespace_rejected(self):
        with self.assertRaisesRegex(PlanError, "canonical"):
            self._load_mutated(lambda d: d.__setitem__("plan_id", "   "))
        with self.assertRaisesRegex(PlanError, "canonical"):
            self._load_mutated(lambda d: d["source_tensors"][0].__setitem__("name", " layer.x"))

    def test_exact_integral_decimal_and_exponent_numbers_are_normalized(self):
        raw = (ROOT / "examples/valid_plan.json").read_text()
        raw = raw.replace('"file_size_bytes": 4096', '"file_size_bytes": 4.096e3', 1)
        raw = raw.replace('"shape": [4, 4]', '"shape": [4.0, 4]', 1)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "integral-decimals.json"
            p.write_text(raw, encoding="utf-8")
            plan, _ = load_plan(p)
            self.assertEqual(plan.raw["source"]["file_size_bytes"], 4096)
            self.assertEqual(plan.source_tensors[0].shape, (4, 4))

    def test_non_integral_json_number_rejected(self):
        raw = (ROOT / "examples/valid_plan.json").read_text().replace('"element_bytes": 2', '"element_bytes": 2.5', 1)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "fractional.json"
            p.write_text(raw, encoding="utf-8")
            with self.assertRaises(PlanError):
                load_plan(p)

    def test_duplicate_json_keys_rejected(self):
        raw = (ROOT / "examples/valid_plan.json").read_text()
        raw = raw.replace('"plan_id": "dense-fixture-001",', '"plan_id": "first", "plan_id": "dense-fixture-001",', 1)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "duplicate.json"
            p.write_text(raw, encoding="utf-8")
            with self.assertRaisesRegex(PlanError, "duplicate JSON object key"):
                load_plan(p)

    def test_unknown_nested_field_rejected(self):
        with self.assertRaisesRegex(PlanError, "unknown fields"):
            self._load_mutated(lambda d: d["source"].__setitem__("unexpected", 1))

    def test_wire_format_requires_utf8(self):
        raw = (ROOT / "examples/valid_plan.json").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "utf16.json"
            path.write_bytes(raw.encode("utf-16"))
            with self.assertRaisesRegex(PlanError, "valid UTF-8 JSON"):
                load_plan(path)

    def test_invalid_utf8_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid_utf8.json"
            path.write_bytes(b'{"plan_id":"\xff"}')
            with self.assertRaisesRegex(PlanError, "valid UTF-8 JSON"):
                load_plan(path)

    def test_boundary_whitespace_rejected_across_text_fields(self):
        mutations = [
            lambda d: d["source"].__setitem__("format", "format "),
            lambda d: d["source"].__setitem__("revision", "\trevision"),
            lambda d: d["target"].__setitem__("runtime", " runtime"),
            lambda d: d["target"].__setitem__("version", "version\n"),
            lambda d: d["target"].__setitem__("platform", " platform"),
            lambda d: d["mappings"][0].__setitem__("source_name", "source "),
            lambda d: d["mappings"][0].__setitem__("target_name", " target"),
            lambda d: d["required_target_names"].__setitem__(0, "required\t"),
        ]
        for mutate in mutations:
            with self.subTest(mutate=mutate), self.assertRaises(PlanError):
                self._load_mutated(mutate)


try:
    import z3  # noqa: F401
    HAVE_Z3 = True
except ImportError:
    HAVE_Z3 = False


@unittest.skipUnless(HAVE_Z3, "Z3 not installed in this authoring environment; CI installs pinned solver")
class Z3Tests(unittest.TestCase):
    def test_valid_plan_obligations_unsat_when_negated(self):
        from autoport.smt import prove_plan_arithmetic
        plan, _ = load_plan(ROOT / "examples/valid_plan.json")
        summary, obligations = prove_plan_arithmetic(plan)
        self.assertTrue(summary.startswith("ARITHMETIC_OBLIGATIONS_PROVED"))
        self.assertTrue(obligations)
        self.assertTrue(all(o.result == "unsat" for o in obligations))
