#!/usr/bin/env python3
"""Mechanical validator for BNDRY custom field schemas (CustomFieldSchema JSON).

Checks the structural and limit rules in the bndry-custom-fields-schema skill that
can be verified deterministically.
Judgement calls (what to capture, grouping, wording) stay with the reviewer.

Usage:
    python3 validate_custom_fields.py [--label-case sentence|title|any] <schema.json> [...]

Severities, in report order:
    REJECTED  BNDRY will reject the schema on save
    SILENT    accepted, but does not do what the author expects
    COSMETIC  convention (label case)
    NOTE      worth knowing, never a failure

Exit codes: 0 no REJECTED or SILENT finding; 1 at least one; 2 file unreadable.
Standard library only.
"""
import argparse
import json
import re
import sys

KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")
TYPE_BRANCHES = ("text", "textarea", "number", "email", "tel", "date", "radio", "select", "checkbox", "repeater", "file")
GROUP_KEYS = {"key", "label", "fieldDefinitions"}
FIELD_KEYS = {"key", "label", "helpText", "rules", *TYPE_BRANCHES}
SNAKE_STRUCTURAL = {
    "field_definitions": "fieldDefinitions", "help_text": "helpText", "number_type": "numberType",
    "min_items": "minItems", "max_items": "maxItems", "add_label": "addLabel",
    "character_set": "characterSet", "field_key": "fieldKey", "fieldDefinition": "fieldDefinitions",
}
RULE_NAMES = {
    "accepted", "alpha", "alphanumeric", "alphaSpaces", "alpha_spaces", "between", "confirm",
    "containsAlpha", "containsAlphanumeric", "containsAlphaSpaces", "containsLowercase",
    "containsNumeric", "containsSymbol", "containsUppercase", "contains_alpha",
    "contains_alphanumeric", "contains_alpha_spaces", "contains_lowercase", "contains_numeric",
    "contains_symbol", "contains_uppercase", "email", "endsWith", "ends_with", "is", "length",
    "lowercase", "matches", "max", "min", "not", "required", "startsWith", "starts_with",
    "symbol", "uppercase", "url",
}
FILE_EXTS = {".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".csv", ".txt", ".odt", ".ods", ".odp",
             ".pdf", ".jpg", ".jpeg", ".png", ".json"}
ORDER = ["REJECTED", "SILENT", "COSMETIC", "NOTE"]


class Report:
    def __init__(self):
        self.rows = []

    def add(self, level, where, msg):
        self.rows.append((level, where, msg))

    def failing(self):
        return any(r[0] in ("REJECTED", "SILENT") for r in self.rows)


def sentence_case_problem(label):
    """True when two or more words start with a capital that is not an acronym or proper name."""
    words = [w for w in re.split(r"[\s/]+", label) if w]
    caps = 0
    for w in words[1:]:
        core = w.strip("()-,.:'\"")
        if len(core) > 1 and core[0].isupper() and core[1:].islower():
            caps += 1
    return caps >= 2


def title_case_problem(label):
    words = [w for w in re.split(r"[\s/]+", label) if w]
    small = {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to", "with"}
    low = [w for w in words[1:] if w.isalpha() and w[0].islower() and w not in small]
    return len(low) >= 2


def check_options(options, where, rep, lo, hi):
    if not isinstance(options, list):
        rep.add("REJECTED", where, "options must be an array")
        return
    if not lo <= len(options) <= hi:
        rep.add("REJECTED", where, f"{len(options)} options; need {lo} to {hi}")
    seen = set()
    for o in options:
        if not isinstance(o, dict) or "value" not in o or "label" not in o:
            rep.add("REJECTED", where, "each option needs a value and a label")
            continue
        for k in ("value", "label"):
            if not isinstance(o[k], str) or not 1 <= len(o[k]) <= 255:
                rep.add("REJECTED", where, f"option {k} must be 1 to 255 characters")
        if o["value"] in seen:
            rep.add("REJECTED", where, f"duplicate option value {o['value']!r}")
        seen.add(o["value"])


def check_field(fd, where, rep, in_repeater, label_case):
    if not isinstance(fd, dict):
        rep.add("REJECTED", where, "field must be an object")
        return None
    for k in fd:
        if k in SNAKE_STRUCTURAL:
            rep.add("REJECTED", where, f"structural name {k!r} must be camelCase ({SNAKE_STRUCTURAL[k]!r})")
        elif k not in FIELD_KEYS:
            rep.add("REJECTED", where, f"unknown key {k!r} (the schema allows no additional properties)")
    key = fd.get("key", "")
    if not isinstance(key, str) or not KEY_RE.match(key) or len(key) > 63:
        rep.add("REJECTED", where, "key must match ^[a-z][a-z0-9_]*$ and be at most 63 characters")
    label = fd.get("label")
    if not isinstance(label, str) or not 1 <= len(label) <= 255:
        rep.add("REJECTED", where, "label must be 1 to 255 characters")
    elif label_case == "sentence" and sentence_case_problem(label):
        rep.add("COSMETIC", where, f"label {label!r} is not sentence case")
    elif label_case == "title" and title_case_problem(label):
        rep.add("COSMETIC", where, f"label {label!r} is not Title Case")
    if len(fd.get("helpText", "")) > 500:
        rep.add("REJECTED", where, "helpText is over 500 characters")
    rules = fd.get("rules", [])
    if not isinstance(rules, list):
        rep.add("REJECTED", where, "rules must be an array")
        rules = []
    if len(rules) > 20:
        rep.add("REJECTED", where, f"{len(rules)} rules; the limit is 20")
    for r in rules:
        if not isinstance(r, dict) or len(r) != 1:
            rep.add("REJECTED", where, "each rule must have exactly one rule branch")
            continue
        name = next(iter(r))
        if name not in RULE_NAMES:
            rep.add("REJECTED", where, f"rule {name!r} does not exist (no date comparison, pattern, regex or uri rules)")
        if name == "required" and not in_repeater:
            rep.add("NOTE", where, "a required rule makes the whole group required at the root, so writing one field "
                    "from one form fails for an entity without the group; prefer no rules on a mapped field")
    branches = [b for b in TYPE_BRANCHES if b in fd]
    if len(branches) != 1:
        rep.add("REJECTED", where, f"exactly one type branch is required; found {branches or 'none'}")
        return None
    t = branches[0]
    cfg = fd[t]
    if not isinstance(cfg, dict):
        rep.add("REJECTED", where, f"{t} must be an object (use {{}} when it has no settings)")
        return t
    for k in cfg:
        if k in SNAKE_STRUCTURAL:
            rep.add("REJECTED", where, f"structural name {k!r} must be camelCase ({SNAKE_STRUCTURAL[k]!r})")
    if t in ("radio", "select"):
        check_options(cfg.get("options"), where, rep, 1, 100)
    elif t == "checkbox" and "options" in cfg:
        check_options(cfg["options"], where, rep, 0, 100)
    elif t == "number":
        nt = cfg.get("numberType", "NUMBER_TYPE_INTEGER")
        if nt in ("NUMBER_TYPE_UNSPECIFIED", "NUMBER_TYPE_INTEGER"):
            rep.add("NOTE", where, "integer number field: a decimal (cents, a percentage) fails the whole save; "
                    "set numberType NUMBER_TYPE_FLOAT for those")
    elif t == "file":
        accept = cfg.get("accept", [])
        if len(accept) > 40:
            rep.add("REJECTED", where, "more than 40 accept entries")
        bad = [a for a in accept if a not in FILE_EXTS]
        if bad:
            rep.add("REJECTED", where, f"unsupported accept entries {bad} (leading dot, supported types only)")
    elif t == "repeater":
        if in_repeater:
            rep.add("REJECTED", where, "nested repeater")
        children = cfg.get("fieldDefinitions")
        if not isinstance(children, list) or not 1 <= len(children) <= 100:
            rep.add("REJECTED", where, "repeater needs 1 to 100 fieldDefinitions")
            children = children if isinstance(children, list) else []
        seen = set()
        for c in children:
            ck = c.get("key") if isinstance(c, dict) else None
            if ck in seen:
                rep.add("REJECTED", where, f"duplicate repeater child key {ck!r}")
            seen.add(ck)
            check_field(c, f"{where}.{ck}", rep, True, label_case)
        mn, mx = cfg.get("minItems"), cfg.get("maxItems")
        for name, v in (("minItems", mn), ("maxItems", mx)):
            if v is not None and not 0 <= v <= 100:
                rep.add("REJECTED", where, f"{name} must be 0 to 100")
        if mn is not None and mx is not None and mn > mx:
            rep.add("REJECTED", where, "minItems is greater than maxItems")
    return t


def check_schema(schema, rep, label_case):
    if not isinstance(schema, dict) or "groups" not in schema:
        wrapper = isinstance(schema, dict) and "schema" in schema
        rep.add("REJECTED", "(root)", 'root must be {"groups": [...]}' + (
            "; remove the outer {name, schema} wrapper" if wrapper else ""))
        return
    for k in schema:
        if k != "groups":
            rep.add("REJECTED", "(root)", f"unknown top-level key {k!r}; the paste box takes only groups")
    groups = schema["groups"]
    if not isinstance(groups, list):
        rep.add("REJECTED", "(root)", "groups must be an array")
        return
    if len(groups) > 20:
        rep.add("REJECTED", "(root)", f"{len(groups)} groups; the limit is 20")
    seen_g = set()
    for g in groups:
        gk = g.get("key", "") if isinstance(g, dict) else ""
        where = f"group {gk}"
        if not isinstance(g, dict):
            rep.add("REJECTED", where, "group must be an object")
            continue
        for k in g:
            if k in SNAKE_STRUCTURAL:
                rep.add("REJECTED", where, f"structural name {k!r} must be camelCase ({SNAKE_STRUCTURAL[k]!r})")
            elif k not in GROUP_KEYS:
                rep.add("REJECTED", where, f"unknown key {k!r}; a group is only key, label and fieldDefinitions (no sub-groups)")
        if not KEY_RE.match(gk) or len(gk) > 63:
            rep.add("REJECTED", where, "key must match ^[a-z][a-z0-9_]*$ and be at most 63 characters")
        if gk in seen_g:
            rep.add("REJECTED", where, "duplicate group key")
        seen_g.add(gk)
        label = g.get("label")
        if not isinstance(label, str) or not 1 <= len(label) <= 255:
            rep.add("REJECTED", where, "label must be 1 to 255 characters")
        elif label_case == "sentence" and sentence_case_problem(label):
            rep.add("COSMETIC", where, f"label {label!r} is not sentence case")
        elif label_case == "title" and title_case_problem(label):
            rep.add("COSMETIC", where, f"label {label!r} is not Title Case")
        fds = g.get("fieldDefinitions", [])
        if not isinstance(fds, list) or not 1 <= len(fds) <= 100:
            rep.add("REJECTED", where, "a group needs 1 to 100 fieldDefinitions")
            fds = fds if isinstance(fds, list) else []
        seen_f = set()
        for fd in fds:
            fk = fd.get("key", "") if isinstance(fd, dict) else ""
            if fk in seen_f:
                rep.add("REJECTED", f"{gk}.{fk}", "duplicate field key in group")
            seen_f.add(fk)
            check_field(fd, f"{gk}.{fk}", rep, False, label_case)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--label-case", choices=("sentence", "title", "any"), default="sentence")
    ap.add_argument("schemas", nargs="+")
    a = ap.parse_args(argv)
    worst = 0
    for path in a.schemas:
        try:
            with open(path, encoding="utf-8") as fh:
                schema = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"{path}: cannot read: {exc}")
            return 2
        rep = Report()
        check_schema(schema, rep, a.label_case)
        print(f"== {path} ==")
        if not rep.rows:
            print("clean: no mechanical findings (judgement-call checks still apply)")
        for level, where, msg in sorted(rep.rows, key=lambda r: ORDER.index(r[0])):
            print(f"[{level}] {where}: {msg}")
        if rep.failing():
            worst = 1
    return worst


if __name__ == "__main__":
    sys.exit(main())
