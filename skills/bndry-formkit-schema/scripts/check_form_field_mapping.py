#!/usr/bin/env python3
"""Two-way check between BNDRY custom field schema(s) and FormKit form templates.

Usage:
    python3 check_form_field_mapping.py --fields individual-custom-fields.json \
        form-a.json form-b.json ...

Reads the `meta.entityField` mappings in each form and checks the custom field ones
(`customFieldValues.<group>.<field>`) against the custom field schema, mirroring what the
app's Sync to entity step and the backend
JSON schema do. It also catches what the app's own mapping check does not: an unknown
destination, a multi-select mapped to a single value, a decimal mapped to an integer
field, and a conditional answer whose gate is not mapped (a blank answer never clears an
old value). Exit 1 when any ERROR is found. Standard library only.

ERROR  = the sync would fail, skip the value, or write the wrong value.
WARN   = works, but stale, ambiguous or surprising.
INFO   = coverage notes.
"""
import argparse
import json
import re
import sys

KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")
CONTAINERS = {"group", "repeater", "list", "multi-step", "step"}
TEXT_INPUTS = {"text", "textarea", "email", "tel", "url"}
DATE_INPUTS = {"datepicker", "date"}
NUM_INPUTS = {"number", "currency", "slider", "rating", "unit"}
CHOICE_INPUTS = {"radio", "select", "dropdown", "autocomplete", "togglebuttons"}
GET_RE = re.compile(r"\$get\(\s*([\w-]+)\s*\)")
NATIVE_ROOTS = {"individual", "company", "trust", "contactInfo", "registration", "externalIds", "annotations", "displayName"}
FIELD_TYPES = ("text", "textarea", "number", "email", "tel", "date", "radio", "select", "checkbox", "repeater", "file")


def ftype(fd):
    return next((t for t in FIELD_TYPES if t in fd), None)


def opt_values(opts):
    return [o["value"] if isinstance(o, dict) else str(o) for o in opts or []]


def match_option(raw, options):
    raw = str(raw).strip()
    if raw in options:
        return raw
    return next((o for o in options if o.lower() == raw.lower()), None)


class Report:
    def __init__(self):
        self.rows = []

    def add(self, level, where, msg):
        self.rows.append((level, where, msg))

    def errors(self):
        return sum(1 for r in self.rows if r[0] == "ERROR")


def check_schema(schema, rep):
    groups = schema.get("groups")
    if not isinstance(groups, list):
        rep.add("ERROR", "schema", 'root must be {"groups": [...]}')
        return {}
    if len(groups) > 20:
        rep.add("ERROR", "schema", f"{len(groups)} groups; the limit is 20")
    fields, seen_g = {}, set()
    for g in groups:
        gk = g.get("key", "")
        if not KEY_RE.match(gk) or len(gk) > 63:
            rep.add("ERROR", f"group {gk!r}", "key must match ^[a-z][a-z0-9_]*$ and be <= 63 chars")
        if gk in seen_g:
            rep.add("ERROR", f"group {gk!r}", "duplicate group key")
        seen_g.add(gk)
        if len(g.get("label", "")) > 255 or not g.get("label"):
            rep.add("ERROR", f"group {gk!r}", "label must be 1-255 chars")
        fds = g.get("fieldDefinitions", [])
        if not 1 <= len(fds) <= 100:
            rep.add("ERROR", f"group {gk!r}", f"{len(fds)} fields; need 1-100")
        seen_f = set()
        for fd in fds:
            k = fd.get("key", "")
            where = f"{gk}.{k}"
            if not KEY_RE.match(k) or len(k) > 63:
                rep.add("ERROR", where, "key must match ^[a-z][a-z0-9_]*$ and be <= 63 chars")
            if k in seen_f:
                rep.add("ERROR", where, "duplicate field key in group")
            seen_f.add(k)
            if len(fd.get("helpText", "")) > 500:
                rep.add("ERROR", where, "helpText over 500 chars")
            if len(fd.get("rules", [])) > 20:
                rep.add("ERROR", where, "more than 20 rules")
            t = ftype(fd)
            if t is None:
                rep.add("ERROR", where, "no type branch set")
            if t in ("radio", "select") and not 1 <= len(fd[t].get("options", [])) <= 100:
                rep.add("ERROR", where, "radio/select need 1-100 options")
            if t == "checkbox" and len(fd[t].get("options", [])) > 100:
                rep.add("ERROR", where, "more than 100 checkbox options")
            if t == "number" and fd["number"].get("numberType", "NUMBER_TYPE_INTEGER") in (
                "NUMBER_TYPE_UNSPECIFIED", "NUMBER_TYPE_INTEGER"
            ):
                rep.add("INFO", where, "integer number field: decimals (e.g. currency totals) are rejected by the backend")
            if any("required" in r for r in fd.get("rules", [])):
                rep.add("WARN", where, "required rule makes the whole group required at root; a partial sync (one form) fails for entities without the group")
            fields[f"customFieldValues.{gk}.{k}"] = fd
    return fields


def walk(nodes, ancestors_if, out, in_repeater=False, path="$"):
    for i, n in enumerate(nodes if isinstance(nodes, list) else []):
        p = f"{path}.{i}"
        if not isinstance(n, dict):
            out["lint"].append((p, "children item is not a JSON object (the app's editor lint rejects this)"))
            continue
        conds = list(ancestors_if)
        if "if" in n:
            conds.append(n["if"])
        kind = n.get("$formkit")
        children = n.get("children")
        if kind in ("repeater", "list"):
            walk(children, conds, out, True, p + ".children")
            continue
        if kind in CONTAINERS or (children is not None and kind is None):
            if isinstance(children, list):
                walk(children, conds, out, in_repeater, p + ".children")
            continue
        n["__conds"] = conds
        n["__rep"] = in_repeater
        n["__path"] = p
        out["nodes"].append(n)
        if isinstance(children, list):
            walk(children, conds, out, in_repeater, p + ".children")


def compat(node, fd, rep, where):
    kind = node.get("$formkit", "text")
    t = ftype(fd)
    multi = node.get("multiple") is True
    form_opts = opt_values(node.get("options"))
    if t in ("file", "repeater") or kind in ("file", "signature"):
        rep.add("ERROR", where, f"{kind} -> custom {t}: not mappable (no catalog target)")
        return
    if t == "number":
        if kind not in NUM_INPUTS and kind not in TEXT_INPUTS | CHOICE_INPUTS:
            rep.add("ERROR", where, f"{kind} -> custom number")
        if kind in TEXT_INPUTS:
            rep.add("WARN", where, "free text into a number field: non-numeric text is skipped")
        if kind in CHOICE_INPUTS and any(not re.fullmatch(r"-?\d+(\.\d+)?", v) for v in form_opts):
            rep.add("ERROR", where, "choice option values must all be numeric for a number field")
        nt = fd["number"].get("numberType", "NUMBER_TYPE_UNSPECIFIED")
        fractional = kind == "currency" or node.get("decimals", 0) or (node.get("step") and float(node["step"]) % 1)
        if fractional and nt != "NUMBER_TYPE_FLOAT":
            rep.add("ERROR", where, "form can emit decimals but the custom number field is integer; set numberType NUMBER_TYPE_FLOAT")
        elif nt != "NUMBER_TYPE_FLOAT" and kind == "number" and node.get("number") != "integer":
            rep.add("WARN", where, 'integer custom number field fed by a form number input that can emit decimals; add `"number": "integer"` to the form field or use NUMBER_TYPE_FLOAT')
    elif t == "date":
        if kind in DATE_INPUTS:
            pass
        elif kind in TEXT_INPUTS:
            rep.add("ERROR", where, "free text into a date field: non-dates are skipped and numeric text such as 5 becomes a wrong date; use a datepicker")
        else:
            rep.add("ERROR", where, f"{kind} -> custom date")
    elif t in ("radio", "select"):
        copts = opt_values(fd[t].get("options"))
        if kind in TEXT_INPUTS:
            rep.add("WARN", where, "free text into a choice field: only exact option values survive")
        elif kind == "checkbox" and not node.get("options"):
            rep.add("ERROR", where, "single checkbox (true/false) into a choice field")
        elif multi or (kind == "checkbox" and node.get("options")) or kind in ("taglist", "transferlist"):
            rep.add("ERROR", where, "multi-select into a single-value custom field: selections are dropped")
        elif kind in CHOICE_INPUTS:
            bad = [v for v in form_opts if match_option(v, copts) is None]
            if bad:
                rep.add("ERROR", where, f"form option values not in the custom field's options (skipped on sync): {bad}")
            unused = [v for v in copts if match_option(v, form_opts) is None]
            if unused:
                rep.add("INFO", where, f"custom options the form can never send: {unused}")
            nonexact = [v for v in form_opts if v not in copts and match_option(v, copts)]
            if nonexact:
                rep.add("WARN", where, f"option values match only by case/whitespace tolerance: {nonexact}")
    elif t == "checkbox":
        copts = opt_values(fd["checkbox"].get("options"))
        if copts:  # list target
            if kind == "checkbox" and node.get("options") or multi or kind in ("taglist", "transferlist"):
                bad = [v for v in form_opts if match_option(v, copts) is None]
                if bad:
                    rep.add("ERROR", where, f"form option values not in the custom checkbox options (whole field skipped): {bad}")
            elif kind in CHOICE_INPUTS:
                bad = [v for v in form_opts if match_option(v, copts) is None]
                if bad:
                    rep.add("ERROR", where, f"form option values not in the custom checkbox options (skipped on sync): {bad}")
                rep.add("INFO", where, "single choice into a multi-option checkbox writes a one-item list")
            elif kind in TEXT_INPUTS:
                rep.add("WARN", where, "free text into a multi-option checkbox: split on commas, and the whole field is skipped unless every item is an option value")
            else:
                rep.add("ERROR", where, f"{kind} cannot fill a multi-option checkbox (needs option values)")
        else:  # bool target
            if kind in CHOICE_INPUTS and not multi:
                nonbool = [v for v in form_opts if v not in ("true", "false")]
                if nonbool:
                    rep.add("ERROR", where, f"choice values {nonbool} into a true/false field: any text other than 'true'/'false' becomes true (including 'no')")
            elif kind == "checkbox" and node.get("options"):
                rep.add("WARN", where, "checkbox group into a true/false field: any selection becomes true")
            elif kind in TEXT_INPUTS:
                rep.add("ERROR", where, "free text into a true/false field: any non-empty text becomes true")
            elif kind not in ("checkbox", "toggle"):
                rep.add("WARN", where, f"{kind} into a true/false field")
    elif t in ("text", "textarea", "email", "tel"):
        if kind in ("file", "signature"):
            rep.add("ERROR", where, f"{kind} cannot be mapped")
        if t == "email" and kind != "email":
            rep.add("WARN", where, "non-email input into a custom email field: the backend rejects the whole save on a bad address")
        if kind == "checkbox" and node.get("options"):
            rep.add("WARN", where, "multi-select into a text field is joined with commas")
        elif kind == "checkbox":
            rep.add("WARN", where, "single checkbox into a text field writes the text 'true' or 'false'")


def check_form(path, forms_nodes, fields, rep, mapped_by):
    out = {"nodes": [], "lint": []}
    walk(forms_nodes, [], out)
    for p, m in out["lint"]:
        rep.add("ERROR", f"{path} {p}", m)
    by_id = {n.get("id"): n for n in out["nodes"] if n.get("id")}
    dests = {}
    for n in out["nodes"]:
        dest = (n.get("meta") or {}).get("entityField") or n.get("entityField")
        if not dest:
            continue
        where = f"{path}:{n.get('name')}"
        if n.get("entityField") and "entityField" not in (n.get("meta") or {}):
            rep.add("WARN", where, "entityField at top level of the node: move it into meta")
        root = dest.split(".")[0]
        if root != "customFieldValues":
            if root not in NATIVE_ROOTS:
                rep.add("ERROR", where, f"unknown entity field root {root!r} in {dest} (silently skipped on sync)")
            continue
        fd = fields.get(dest)
        if fd is None:
            rep.add("ERROR", where, f"destination {dest} does not exist in the custom field schema (silently skipped on sync)")
            continue
        mapped_by.setdefault(dest, []).append(path)
        dests.setdefault(dest, []).append(n.get("name"))
        if n["__rep"]:
            if ftype(fd) not in ("text", "textarea"):
                rep.add("ERROR", where, "mapped from a repeater: only text-shaped custom fields accept it (rows are comma-joined); others are skipped")
            continue
        compat(n, fd, rep, where)
        if fd and any(k in fd for k in ("rules",)) and fd.get("rules"):
            rep.add("WARN", where, "custom field has validation rules: a synced value that breaks one fails the whole entity save")
        # staleness: empty/hidden answers never overwrite
        kind = n.get("$formkit", "text")
        if n["__conds"]:
            gates = {g for c in n["__conds"] for g in GET_RE.findall(c)}
            unmapped = [g for g in gates if g in by_id and not (by_id[g].get("meta") or {}).get("entityField")]
            if unmapped:
                rep.add("WARN", where, f"mapped field is conditional; its gate(s) {unmapped} are not mapped, so a later 'No' leaves the old value looking current")
        if kind in ("checkbox", "radio", "toggle") and "value" not in n and not node_required(n):
            rep.add("WARN", where, "optional mapped checkbox/radio has no default `value`: an untouched answer writes nothing and an old value stays")
        if kind in ("checkbox", "radio", "toggle") and n["__conds"]:
            rep.add("WARN", where, "mapped checkbox/radio sits behind a condition: when hidden it is not submitted and cannot overwrite an old value")
    for dest, names in dests.items():
        if len(names) > 1:
            rep.add("WARN", f"{path}", f"{dest} is written by {len(names)} fields in this form ({names}); last one wins")


def node_required(n):
    v = n.get("validation")
    return isinstance(v, str) and "required" in v.split("|")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fields", required=True)
    ap.add_argument("forms", nargs="+")
    a = ap.parse_args()
    rep = Report()
    with open(a.fields) as fp:
        schema = json.load(fp)
    fields = check_schema(schema, rep)
    mapped_by = {}
    for f in a.forms:
        with open(f) as fp:
            doc = json.load(fp)
        if not isinstance(doc, list):
            rep.add("ERROR", f, "form root must be an array")
            continue
        check_form(f, doc, fields, rep, mapped_by)
    for dest in fields:
        if dest not in mapped_by:
            rep.add("INFO", dest, "custom field not mapped from any form (data must be keyed by hand or by script)")
        elif len(set(mapped_by[dest])) > 1:
            rep.add("WARN", dest, f"written by several forms: {sorted(set(mapped_by[dest]))}; a later sync overwrites an earlier one")
    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    for level, where, msg in sorted(rep.rows, key=lambda r: order[r[0]]):
        print(f"{level:5} {where}: {msg}")
    print(f"-- {rep.errors()} error(s), {sum(1 for r in rep.rows if r[0]=='WARN')} warning(s)")
    return 1 if rep.errors() else 0


if __name__ == "__main__":
    sys.exit(main())
