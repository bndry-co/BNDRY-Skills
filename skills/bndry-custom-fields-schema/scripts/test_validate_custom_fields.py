#!/usr/bin/env python3
"""Tests for validate_custom_fields.py and the process-group template pair.
Run: python3 test_validate_custom_fields.py"""
import copy
import glob
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.normpath(os.path.join(HERE, "..", ".."))
TEMPLATES = os.path.join(HERE, "..", "templates")
sys.path.insert(0, HERE)
import validate_custom_fields as v  # noqa: E402


def fd(key, label=None, **branch):
    return {"key": key, "label": label or key.replace("_", " ").capitalize(), **branch}


def schema(*fields, groups=None):
    return {"groups": groups or [{"key": "g", "label": "Group", "fieldDefinitions": list(fields)}]}


def run(sch, label_case="sentence"):
    rep = v.Report()
    v.check_schema(sch, rep, label_case)
    return rep.rows


def has(rows, level, text):
    return any(r[0] == level and text in r[2] for r in rows)


class ValidatorTests(unittest.TestCase):
    def test_clean(self):
        rows = run(schema(fd("a", text={}), fd("b", radio={"options": [{"value": "x", "label": "X"}]})))
        self.assertEqual([r for r in rows if r[0] in ("REJECTED", "SILENT")], [])

    def test_wrapper_root(self):
        self.assertTrue(has(run({"name": "n", "schema": {"groups": []}}), "REJECTED", "outer {name, schema} wrapper"))

    def test_snake_case_structural_name(self):
        sch = {"groups": [{"key": "g", "label": "G", "field_definitions": []}]}
        self.assertTrue(has(run(sch), "REJECTED", "camelCase"))

    def test_unknown_key_and_subgroup(self):
        sch = {"groups": [{"key": "g", "label": "G", "groups": [], "fieldDefinitions": [fd("a", text={})]}]}
        self.assertTrue(has(run(sch), "REJECTED", "no sub-groups"))

    def test_type_branch_rules(self):
        self.assertTrue(has(run(schema(fd("a"))), "REJECTED", "exactly one type branch"))
        self.assertTrue(has(run(schema(fd("a", text={}, date={}))), "REJECTED", "exactly one type branch"))

    def test_duplicate_keys(self):
        rows = run(schema(fd("a", text={}), fd("a", text={})))
        self.assertTrue(has(rows, "REJECTED", "duplicate field key"))

    def test_radio_needs_options(self):
        self.assertTrue(has(run(schema(fd("a", radio={"options": []}))), "REJECTED", "need 1 to 100"))

    def test_limits(self):
        f = fd("a", text={})
        f["helpText"] = "x" * 501
        self.assertTrue(has(run(schema(f)), "REJECTED", "helpText"))
        many = [{"key": f"g{i}", "label": "G", "fieldDefinitions": [fd("a", text={})]} for i in range(21)]
        self.assertTrue(has(run({"groups": many}), "REJECTED", "21 groups"))
        self.assertTrue(has(run(schema()), "REJECTED", "1 to 100 fieldDefinitions"))

    def test_nested_repeater(self):
        inner = fd("inner", repeater={"fieldDefinitions": [fd("x", text={})]})
        outer = fd("outer", repeater={"fieldDefinitions": [inner]})
        self.assertTrue(has(run(schema(outer)), "REJECTED", "nested repeater"))

    def test_rule_names(self):
        f = fd("a", text={}, rules=[{"pattern": {}}])
        self.assertTrue(has(run(schema(f)), "REJECTED", "does not exist"))
        f = fd("a", text={}, rules=[{"required": {}}])
        rows = run(schema(f))
        self.assertTrue(has(rows, "NOTE", "whole group required"))
        self.assertFalse(has(rows, "REJECTED", ""))

    def test_file_accept(self):
        self.assertTrue(has(run(schema(fd("a", file={"accept": [".pdf", ".mp4"]}))), "REJECTED", ".mp4"))
        self.assertFalse(has(run(schema(fd("a", file={"accept": [".pdf", ".json"]}))), "REJECTED", ""))

    def test_integer_number_note(self):
        self.assertTrue(has(run(schema(fd("a", number={}))), "NOTE", "integer number field"))
        self.assertFalse(has(run(schema(fd("a", number={"numberType": "NUMBER_TYPE_FLOAT"}))), "NOTE", "integer"))

    def test_label_case(self):
        rows = run(schema(fd("a", "Source Of Funds", text={})))
        self.assertTrue(has(rows, "COSMETIC", "not sentence case"))
        self.assertFalse(has(run(schema(fd("a", "Source of funds", text={}))), "COSMETIC", ""))
        self.assertFalse(has(run(schema(fd("a", "AUSTRAC registration number", text={}))), "COSMETIC", ""))
        self.assertFalse(has(run(schema(fd("a", "Source Of Funds", text={})), "any"), "COSMETIC", ""))


class MirrorTests(unittest.TestCase):
    def test_shared_references_are_identical_in_both_schema_skills(self):
        for name in ("form-field-mapping.md", "bndry-style-reference.md"):
            with self.subTest(reference=name):
                with open(os.path.join(SKILLS, "bndry-custom-fields-schema", "references", name)) as a, \
                        open(os.path.join(SKILLS, "bndry-formkit-schema", "references", name)) as b:
                    self.assertEqual(a.read(), b.read())


class TemplateTests(unittest.TestCase):
    def test_templates_have_no_failures(self):
        for path in sorted(glob.glob(os.path.join(TEMPLATES, "*.json"))):
            if path.endswith(".form.json"):
                continue
            with self.subTest(template=os.path.basename(path)):
                with open(path) as fh:
                    rows = run(json.load(fh))
                self.assertEqual([r for r in rows if r[0] in ("REJECTED", "SILENT", "COSMETIC")], [])

    def test_process_group_pair_passes_the_mapping_check(self):
        checker = os.path.join(SKILLS, "bndry-formkit-schema", "scripts", "check_form_field_mapping.py")
        validator = os.path.join(SKILLS, "bndry-formkit-schema", "scripts", "validate_schema.py")
        fields = os.path.join(TEMPLATES, "process-group.json")
        form = os.path.join(TEMPLATES, "process-group.form.json")
        out = subprocess.run([sys.executable, checker, "--fields", fields, form], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertIn("0 error(s), 0 warning(s)", out.stdout)
        out = subprocess.run([sys.executable, validator, form], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertIn("0 finding(s)", out.stdout)


if __name__ == "__main__":
    unittest.main()
