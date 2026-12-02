#!/usr/bin/env python3
"""Each templates/snippets/*.json must pass both validators when dropped into a step.
Run: python3 test_snippets.py"""
import glob
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SNIPPETS = sorted(glob.glob(os.path.join(HERE, "..", "templates", "snippets", "*.json")))
H2 = "text-midnight-700 font-bold dark:text-midnight-300 !block mb-1.5 formkit-label !col-span-2"


def form_for(snippet):
    return [{"$formkit": "multi-step", "name": "snippet_test", "tab-style": "progress",
             "outerClass": "!max-w-none", "wrapperClass": "!max-w-none",
             "children": [{"$formkit": "step", "name": "details", "label": "Details",
                           "stepInnerClass": "grid grid-cols-2 gap-4",
                           "children": [{"$el": "h2", "children": "Details", "attrs": {"class": H2}}] + snippet["formNodes"]}]}]


def run(script, *args):
    out = subprocess.run([sys.executable, os.path.join(HERE, script), *args], capture_output=True, text=True)
    return out.returncode, out.stdout


class SnippetTests(unittest.TestCase):
    def test_there_are_snippets(self):
        self.assertGreaterEqual(len(SNIPPETS), 6)

    def test_each_snippet(self):
        for path in SNIPPETS:
            with self.subTest(snippet=os.path.basename(path)):
                with open(path) as fh:
                    snippet = json.load(fh)
                for key in ("snippet", "use", "formNodes", "customFieldGroup", "notes"):
                    self.assertIn(key, snippet)
                with tempfile.TemporaryDirectory() as d:
                    form = os.path.join(d, "form.json")
                    with open(form, "w") as fh:
                        json.dump(form_for(snippet), fh)
                    rc, out = run("validate_schema.py", form)
                    self.assertEqual(rc, 0, out)
                    self.assertIn("0 finding(s)", out)
                    if snippet["customFieldGroup"]:
                        fields = os.path.join(d, "fields.json")
                        with open(fields, "w") as fh:
                            json.dump({"groups": [snippet["customFieldGroup"]]}, fh)
                        rc, out = run("check_form_field_mapping.py", "--fields", fields, form)
                        self.assertEqual(rc, 0, out)
                        self.assertNotIn("WARN", out)


if __name__ == "__main__":
    unittest.main()
