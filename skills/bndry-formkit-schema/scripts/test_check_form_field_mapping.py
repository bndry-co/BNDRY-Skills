#!/usr/bin/env python3
"""Tests for check_form_field_mapping.py. Run: python3 test_check_form_field_mapping.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_form_field_mapping.py")


def opts(*values):
    return [{"value": v, "label": v.title()} for v in values]


def schema(*fields):
    return {"groups": [{"key": "g", "label": "G", "fieldDefinitions": list(fields)}]}


def fd(key, **branch):
    return {"key": key, "label": key.title(), **branch}


def node(kind, name, field, **extra):
    n = {"$formkit": kind, "name": name, "id": name, "label": name.title(), "meta": {"entityField": f"customFieldValues.g.{field}"}}
    n.update(extra)
    return n


def run(fields, form):
    with tempfile.TemporaryDirectory() as d:
        fp, mp = os.path.join(d, "fields.json"), os.path.join(d, "form.json")
        for path, data in ((fp, fields), (mp, form)):
            with open(path, "w") as fh:
                json.dump(data, fh)
        out = subprocess.run([sys.executable, "-I", SCRIPT, "--fields", fp, mp], capture_output=True, text=True)
        return out.returncode, out.stdout


def step(*children):
    return [{"$formkit": "multi-step", "name": "f", "children": [{"$formkit": "step", "name": "s", "children": list(children)}]}]


class CheckerTests(unittest.TestCase):
    def assertFinding(self, out, level, text):
        self.assertTrue(any(l.startswith(level) and text in l for l in out.splitlines()), f"no {level} containing {text!r} in:\n{out}")

    def assertNoFinding(self, out, level, text=""):
        self.assertFalse(any(l.startswith(level) and text in l for l in out.splitlines()), f"unexpected {level} {text!r} in:\n{out}")

    def test_clean(self):
        s = schema(fd("note", text={}), fd("when", date={}), fd("choice", radio={"options": opts("yes", "no")}))
        f = step(node("text", "note", "note"), node("datepicker", "when", "when"), node("radio", "choice", "choice", options=["yes", "no"], value="no"))
        rc, out = run(s, f)
        self.assertEqual(rc, 0, out)

    def test_unknown_destination(self):
        rc, out = run(schema(fd("note", text={})), step(node("text", "x", "nope")))
        self.assertEqual(rc, 1)
        self.assertFinding(out, "ERROR", "does not exist in the custom field schema")

    def test_unknown_native_root(self):
        f = step({"$formkit": "text", "name": "x", "meta": {"entityField": "riskDetails.riskRating"}})
        rc, out = run(schema(fd("note", text={})), f)
        self.assertEqual(rc, 1)
        self.assertFinding(out, "ERROR", "unknown entity field root")

    def test_native_known_root_ok(self):
        f = step({"$formkit": "text", "name": "x", "meta": {"entityField": "individual.occupation"}})
        rc, out = run(schema(fd("note", text={})), f)
        self.assertNoFinding(out, "ERROR")

    def test_yes_no_radio_into_bare_checkbox(self):
        rc, out = run(schema(fd("flag", checkbox={})), step(node("radio", "flag", "flag", options=["yes", "no"], value="no")))
        self.assertEqual(rc, 1)
        self.assertFinding(out, "ERROR", "'no'")

    def test_multiselect_into_single_value(self):
        s = schema(fd("pick", radio={"options": opts("a", "b")}))
        rc, out = run(s, step(node("dropdown", "pick", "pick", multiple=True, options=["a", "b"])))
        self.assertEqual(rc, 1)
        self.assertFinding(out, "ERROR", "multi-select into a single-value")

    def test_decimal_into_integer(self):
        s = schema(fd("amount", number={}))
        rc, out = run(s, step(node("currency", "amount", "amount")))
        self.assertEqual(rc, 1)
        self.assertFinding(out, "ERROR", "NUMBER_TYPE_FLOAT")
        s = schema(fd("amount", number={"numberType": "NUMBER_TYPE_FLOAT"}))
        rc, out = run(s, step(node("currency", "amount", "amount")))
        self.assertNoFinding(out, "ERROR")

    def test_free_text_into_date(self):
        rc, out = run(schema(fd("when", date={})), step(node("text", "when", "when")))
        self.assertEqual(rc, 1)
        self.assertFinding(out, "ERROR", "wrong date")

    def test_option_mismatch(self):
        s = schema(fd("pick", radio={"options": opts("a", "b")}))
        rc, out = run(s, step(node("radio", "pick", "pick", options=["a", "zzz"], value="a")))
        self.assertEqual(rc, 1)
        self.assertFinding(out, "ERROR", "not in the custom field's options")

    def test_conditional_with_unmapped_gate(self):
        s = schema(fd("when", date={}))
        gate = {"$formkit": "radio", "name": "gate", "id": "gate", "options": ["yes", "no"], "value": "no"}
        f = step(gate, node("datepicker", "when", "when", **{"if": "$get(gate).value === 'yes'"}))
        rc, out = run(s, f)
        self.assertFinding(out, "WARN", "gate(s)")

    def test_optional_checkbox_needs_default(self):
        s = schema(fd("tick", checkbox={}))
        rc, out = run(s, step(node("checkbox", "tick", "tick")))
        self.assertFinding(out, "WARN", "no default")
        rc, out = run(s, step(node("checkbox", "tick", "tick", value=False)))
        self.assertNoFinding(out, "WARN", "no default")

    def test_repeater_child_into_number(self):
        s = schema(fd("n", number={}))
        f = step({"$formkit": "repeater", "name": "rows", "children": [node("number", "n", "n")]})
        rc, out = run(s, f)
        self.assertEqual(rc, 1)
        self.assertFinding(out, "ERROR", "repeater")

    def test_bare_string_in_children(self):
        f = step({"$el": "div", "children": ["loose text"]})
        rc, out = run(schema(fd("note", text={})), f)
        self.assertEqual(rc, 1)
        self.assertFinding(out, "ERROR", "not a JSON object")

    def test_two_writers_one_destination(self):
        s = schema(fd("note", text={}))
        rc, out = run(s, step(node("text", "a", "note"), node("text", "b", "note")))
        self.assertFinding(out, "WARN", "last one wins")

    def test_single_choice_into_checkbox_list(self):
        s = schema(fd("acts", checkbox={"options": opts("a", "b")}))
        rc, out = run(s, step(node("radio", "acts", "acts", options=["a", "b"], value="a")))
        self.assertEqual(rc, 0, out)
        self.assertFinding(out, "INFO", "one-item list")

    def test_unmapped_custom_field(self):
        s = schema(fd("note", text={}), fd("orphan", text={}))
        rc, out = run(s, step(node("text", "note", "note")))
        self.assertFinding(out, "INFO", "not mapped from any form")

    def test_required_rule_on_mapped_field(self):
        s = schema(fd("note", text={}, rules=[{"required": {}}]))
        rc, out = run(s, step(node("text", "note", "note")))
        self.assertFinding(out, "WARN", "required")


if __name__ == "__main__":
    unittest.main()
