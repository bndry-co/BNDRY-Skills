#!/usr/bin/env python3
"""Tests for the editor-lint port in validate_schema.py. Run: python3 test_validate_schema.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate_schema as vs  # noqa: E402


def findings(schema):
    v = vs.Validator()
    v.run(schema)
    return [(sev, rule) for sev, _, rule, _ in v.findings]


def step(*children):
    return [{"$formkit": "multi-step", "name": "f", "tab-style": "progress", "outerClass": "!max-w-none",
             "wrapperClass": "!max-w-none", "children": [{"$formkit": "step", "name": "s", "label": "S",
             "stepInnerClass": "grid grid-cols-2 gap-4", "children": list(children)}]}]


class EditorLintTests(unittest.TestCase):
    def test_bare_string_child_is_an_error(self):
        f = findings(step({"$el": "div", "attrs": {"class": "!col-span-2"}, "children": ["loose text"]}))
        self.assertIn((vs.BUG, "editor-lint-not-object"), f)

    def test_nested_span_is_clean(self):
        node = {"$el": "div", "attrs": {"class": "!col-span-2"}, "children": [{"$el": "span", "children": "text"}]}
        self.assertNotIn("editor-lint-not-object", [r for _, r in findings(step(node))])

    def test_dropdown_without_options_warns_but_currency_does_not(self):
        base = {"outerClass": "!col-span-2", "label": "L"}
        self.assertIn((vs.TYPE, "editor-lint-needs-options"),
                      findings(step({"$formkit": "dropdown", "name": "d", **base})))
        cur = {"$formkit": "currency", "name": "c", "currency": "AUD", "displayLocale": "en-AU",
               "decimals": 2, "minDecimals": 2, "min": 0, **base}
        self.assertNotIn("editor-lint-needs-options", [r for _, r in findings(step(cur))])

    def test_unknown_entity_root_warns(self):
        node = {"$formkit": "text", "name": "t", "outerClass": "!col-span-2", "meta": {"entityField": "riskDetails.x"}}
        self.assertIn((vs.TYPE, "editor-lint-entity-root"), findings(step(node)))

    def test_custom_field_path_is_known(self):
        node = {"$formkit": "text", "name": "t", "outerClass": "!col-span-2",
                "meta": {"entityField": "customFieldValues.g.k"}}
        self.assertNotIn("editor-lint-entity-root", [r for _, r in findings(step(node))])

    def test_json_is_a_supported_file_extension(self):
        node = {"$formkit": "file", "name": "f", "outerClass": "!col-span-2", "accept": ".pdf,.json"}
        self.assertNotIn("unsupported-accept", [r for _, r in findings(step(node))])


if __name__ == "__main__":
    unittest.main()
