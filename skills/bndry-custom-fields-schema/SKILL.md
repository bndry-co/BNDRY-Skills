---
name: bndry-custom-fields-schema
description: Generate BNDRY custom field schemas (JSON), designed together with the forms that fill them, from freeform notes, lists, or CSVs describing fields to add to Individual, Company, or Trust entities in BNDRY. Use whenever the user mentions custom fields, extending the BNDRY data model, adding fields to entities, CustomFieldSetting, CustomFieldSchema, or pastes a CSV/list of fields they want to capture. Also trigger when someone says "add a custom field for X in BNDRY", "extend the individual entity with Y", "I need a schema for Z in our tenant", or asks to write JSON that will be pasted into BNDRY's Settings page. The output is a `CustomFieldSchema` JSON object (a top-level `groups` array) ready to paste into BNDRY's Settings UI.
argument-hint: "[schema-json-or-csv-or-description] [--audit | --build]"
compatibility: Python 3 (standard library) runs the bundled validator.
---

# BNDRY custom field schema generator

This skill generates and audits `CustomFieldSchema` JSON for BNDRY entities (Individual, Company, Trust). Output is a `{ "groups": [...] }` payload ready to paste into BNDRY's Settings page.

Before building, consult `references/references.md` — it is the bundled source of truth for available field types, validation rules, and JSON encoding. Do not proceed without reading it.

**What custom fields are for:** extending entity data with fields that BNDRY doesn't capture natively. Before adding a field, consider whether it's already captured via core entity fields, registrations, contacts, annotations, external ids, tags, risk details, activity logs, notes, or forms. Custom fields are for structured data that genuinely has no home elsewhere.

**Custom fields and forms are designed together.** Values usually arrive through a form (`meta.entityField` plus a manual Sync to entity step), so the field types, option values and freshness rules depend on the form. Read [references/form-field-mapping.md](references/form-field-mapping.md) before planning, and use the `bndry-formkit-schema` skill for the form side.

---

## 1. Parse Arguments and Determine Mode

Interpret `$ARGUMENTS` to determine the workflow:

**Audit mode** — validate an existing schema and report violations:
- **`--audit`** with no other content → prompt the user to paste their schema
- **`--audit <file-path>`** → read the file, validate, report violations
- **JSON file path** (e.g. `schemas/individual.json`, ends in `.json`) → **Audit mode** — read the file, validate
- **Pasted JSON in conversation** with no other instructions → **Audit mode** — treat inline JSON as the schema to validate

**Build mode** — generate a new schema from requirements:
- **`--build`** with no other content → ask the user for their requirements (entity type, fields, groups)
- **`--build <file-path>`** → read the file (CSV or JSON field list) as source requirements and generate a schema
- **`--build "<description>"`** → treat the quoted string as a natural language description of the fields to generate
- **CSV file path** (e.g. `fields.csv`, ends in `.csv`) → **Build mode** — read the CSV as field specifications and generate a schema
- **No arguments / natural language description only** → **Build mode** — generate a new schema from requirements in the conversation

If a file path is given, read it immediately before proceeding.

### Schema update workflow

If the operator provides both an existing schema and new requirements (e.g. "update this schema to add X"), this is not a distinct mode — handle it as:

1. **Audit** the existing schema to identify what is wrong or outdated
2. **Build** a new schema from the new requirements, carrying forward **every** field from the existing schema

**Never remove a field from the existing schema** as part of this workflow unless the operator has explicitly approved its removal. Fields that look stale, redundant, or off-style still get carried forward — flag them in the summary instead. If you genuinely cannot fix a malformed field without removing it, ask the operator before acting.

Tell the operator: "I'll audit your existing schema first, then build a revised version incorporating the existing fields and your new requirements. I won't drop any of your existing fields unless you tell me to." If the operator has not pasted their existing schema, ask for it before proceeding, and ask for the **live** schema from Settings (a paste replaces the whole schema, so a stale copy silently drops fields). Treat an update as additions only: renaming a key or changing a type strands values already written (see Revisions and migration).

---

## 2. Planning Phase (all modes)

Before writing or auditing any JSON:

- Confirm the entity type: `individual`, `company`, or `trust`. If not stated, ask — do not default.
- **Ask for the forms first.** If forms will fill these fields, get them (or their field lists) and design both together: write the field map from [form-field-mapping.md](references/form-field-mapping.md) section 9 before any JSON, with one group per form and a "last completed" date in each.
- **Propose in tiers**: the minimum the customer will filter on or a CEL rule will read, then extras. Every field must be fillable from a form input, an import or an API write; a field nothing fills stays empty.
- **Ask once which label case to use** (group, field and option labels) and recommend sentence case; use it if the user does not choose. Apply the same case in the forms.
- Confirm field groupings, types, required/optional status, and any validation the user wants
- If a CSV or list is provided, read it fully before asking questions — only ask about things that are genuinely ambiguous after reading
- If requirements are ambiguous, ask one consolidated clarifying question before generating
- For anything the user asked for that isn't supported (date comparisons, conditional logic, cross-field validation), flag it **before generating** — do not silently omit or approximate

Good reasons to ask before proceeding:
- Entity type not specified
- "Choose from a list" with no indication of radio vs select vs checkbox
- A validation constraint that doesn't exist (e.g. "must be over 18" on a date field)
- A CSV column whose meaning is unclear

Do not ask about trivial things — derive a sensible default and note it in the summary.

---

## 3. Build Phase

### Reference templates

Before generating, read the template for the relevant entity type to understand what good looks like — the groups that are typically used, how fields are named and typed, and what level of detail is appropriate. Do not copy the template verbatim; generate the schema fresh from the user's requirements.

- `templates/individual.json` — employment type/industry, source of funds, source of wealth
- `templates/company.json` — business profile, operations, payment solutions, AUSTRAC
- `templates/trust.json` — trust profile (deed date, purpose, industry), operations, payment solutions, AUSTRAC

### Build checklist

Copy and check off as you work:

```
Schema build checklist:
- [ ] Entity type confirmed (individual / company / trust)
- [ ] Fields not already captured natively (core fields, registrations, contacts, tags, risk details, activity logs, notes, forms)
- [ ] Unsupported validation requests intercepted and surfaced explicitly (date comparisons, conditional logic, cross-field beyond `confirm`) — never silently omit
- [ ] All structural field names are camelCase — check every key in the output against the closed list: `fieldDefinitions`, `helpText`, `numberType`, `minItems`, `maxItems`, `addLabel`, `characterSet`, `fieldKey`. These are the only names that must be camelCase; field `key` values use snake_case and that is correct.
- [ ] Field and group ordering preserves input order — do not reorder for aesthetic reasons
- [ ] All group keys match ^[a-z][a-z0-9_]*$ (lowercase, starts with letter, underscores only, ≤ 63 chars)
- [ ] Group keys are unique within the schema
- [ ] All field keys match ^[a-z][a-z0-9_]*$ (same rules as above)
- [ ] Field keys are unique within each group
- [ ] Every field has exactly one type branch set — even types with no config use {}
- [ ] Every validation rule has exactly one rule branch set
- [ ] radio and select fields have at least one option
- [ ] repeater has at least one entry in `fieldDefinitions`, all child keys unique within the repeater, and contains no nested repeater
- [ ] repeater.minItems ≤ repeater.maxItems (when both are set)
- [ ] `file` fields: every value in `accept` is one of the supported extensions (`.doc`, `.docx`, `.ppt`, `.pptx`, `.xls`, `.xlsx`, `.csv`, `.txt`, `.odt`, `.ods`, `.odp`, `.pdf`, `.jpg`, `.jpeg`, `.png`, `.json`); leading dot included; `accept` may be omitted to allow all supported types
- [ ] No date comparison rules used (they don't exist)
- [ ] Output shape is { "groups": [...] } — not wrapped in { "name": ..., "schema": { ... } }
- [ ] Optional fields explicitly called out in summary
- [ ] Unsupported requests noted in summary with alternatives offered
- [ ] Output JSON validated with `scripts/validate_custom_fields.py` (see post-generation validation below) and every REJECTED or SILENT finding fixed
- [ ] Field map written, one group per form, a required "last completed" date in each mapped group (form-field-mapping.md)
- [ ] Types chosen for the form inputs that fill them: a Yes/No gate is a `radio` (never a bare checkbox); a tick-list where each tick is filtered or gates a section is one bare `checkbox` per option; amounts with cents are `number` with `NUMBER_TYPE_FLOAT`; option values are lowercase and identical to the form's
- [ ] No `required` rule and no other rules on a field a form writes (a required rule makes the whole group required at the root)
- [ ] `number` fields: integer unless `numberType` is `NUMBER_TYPE_FLOAT`; a decimal sent to an integer field fails the whole save
- [ ] Labels use the case agreed at planning, consistently, and match the forms; `helpText` at most 500 characters
- [ ] Keys are stable (frozen before the first production sync); a changed schema is additions only, with the migration impact stated in the summary

---

## 4. Audit Phase (audit mode only)

**Never delete an existing field from a schema during an audit.** Audit mode reports violations and proposes fixes — it does not remove fields. Even when a field is malformed, deprecated, off-style, or appears redundant, leave it in place and flag it. The only path to removing a field is the operator explicitly approving the removal. If a fix to a violation would require removing the field (e.g. an unrecoverably broken type branch), surface the trade-off and ask before acting.

The same rule applies in the [schema update workflow](#schema-update-workflow): when carrying fields forward from an existing schema into a revised version, every field from the original schema must be preserved unless the operator has explicitly approved its removal.

Validate the schema against all rules. For each violation found, report:

- **Rule violated**
- **Location** (group key / field key / JSON path)
- **Severity**: Rejected by BNDRY, Silent bug, or Cosmetic
- **Fix**: The specific corrected value or change — not just a description of what is wrong. Example: `Fix: Rename field key "tax_file_number" → "taxFileNumber"`

If no violations are found, output: **"Schema is valid — safe to paste."** Do not produce an empty report.

**Audit checklist — ordered by severity:**

**Rejected by BNDRY (hard failures):**
- Wrong root shape — schema wrapped in `{ "name": ..., "schema": { ... } }` instead of `{ "groups": [...] }`
- Any `snake_case` structural field names (`field_definitions`, `help_text`, `number_type`, `min_items`, `max_items`, `add_label`, `character_set`, `field_key`) — every field with one of these will fail individually
- Use of `fieldDefinition` (singular) inside a `repeater` — the schema only defines `fieldDefinitions` (plural array). Convert to `fieldDefinitions: [ ... ]`.
- Any field missing a type branch entirely
- Any field with more than one type branch set
- Any validation rule with more than one rule branch set
- radio or select field with zero options
- Group or field key not matching `^[a-z][a-z0-9_]*$`
- Duplicate group keys within the schema
- Duplicate field keys within a group
- More than 20 groups in the schema
- More than 100 field definitions in a group
- More than 20 rules on a field
- More than 100 options on a radio / select / checkbox
- Nested repeater (any child in `repeater.fieldDefinitions` that itself uses a `repeater` type)
- Repeater with empty or missing `fieldDefinitions`, or duplicate child `key` values within the same repeater
- More than 100 child fields in a repeater's `fieldDefinitions`
- `repeater.minItems` > `repeater.maxItems`
- `file` field with any `accept` entry not in the supported set (`.doc`, `.docx`, `.ppt`, `.pptx`, `.xls`, `.xlsx`, `.csv`, `.txt`, `.odt`, `.ods`, `.odp`, `.pdf`, `.jpg`, `.jpeg`, `.png`, `.json`) or missing the leading `.`
- `file` field with more than 40 entries in `accept`
- Group with no `fieldDefinitions` (a group needs 1 to 100), `helpText` over 500 characters, a label over 255 characters
- Any unknown key on a group or field (the schema allows no additional properties), including sub-groups

**Silent bugs:**
- A `required` rule (or any rule) on a field a form writes: it makes the whole group required at the root, so a sync from one form fails for entities without the group, and a value that breaks a rule fails the whole entity save
- A `number` field fed decimals (currency, percentages) without `NUMBER_TYPE_FLOAT`: the whole save fails
- Option values that differ from the form's option values (the value is skipped at sync), or a Yes/No question typed as a bare `checkbox`
- A group that has no "last completed" date, or a dependent field with no gate field next to it: nothing shows whether a value is current
- Any date comparison validation rule (doesn't exist — BNDRY will reject the rule but may not surface a clear error)
- Any conditional logic attempt in the schema (not supported — fields silently always render)
- Any cross-field validation other than `confirm` (not supported)
- `repeater.minItems` or `repeater.maxItems` set to values outside 0–100

**Cosmetic / conventions:**
- Group, field or option labels not in the case agreed at planning (default sentence case), or a different case from the forms' labels
- `helpText`, `placeholder`, or `$el` heading text breaches the BNDRY style reference (see `references/bndry-style-reference.md`) — sentence case, no full stops inside acronyms, no double spaces, Australian English, no banned filler phrases
- Key not following a label-derived convention is **not** a finding: keys must be valid, unique and stable, and a key that differs from its label is fine (and often better). Only flag a key that is misleading, or one that changed from an earlier revision.

---

## 5. Output

- **Build mode**: Output the complete JSON schema in a fenced `json` block, ready to paste into BNDRY Settings. Follow with the pre-paste instructions and summary described below.
- **Audit mode**: Output a findings report grouped by severity (Rejected by BNDRY → Silent bugs → Cosmetic). If no violations are found, output "Schema is valid — safe to paste." and stop.

### Post-generation JSON validation

After generating the JSON block, write it to a file and run the validator before presenting it:

```bash
python3 scripts/validate_custom_fields.py <schema.json>
```

It checks the root shape, structural names, key and label rules, type branches, rule names, options, repeaters, file types, every limit, and label case (`--label-case sentence|title|any`, default sentence). Fix every REJECTED and SILENT finding and re-run; mention NOTE and COSMETIC findings in the summary. For forms that fill the fields, also run `python3 ../bndry-formkit-schema/scripts/check_form_field_mapping.py --fields <schema.json> <form.json> ...` (see form-field-mapping.md section 10). If the validator cannot run, check the JSON parses with `python3 -c "import json,sys; json.load(open(sys.argv[1]))" <file>` (or `jq .`) and say the full validation was skipped. If the JSON cannot be fixed, present it with a prominent warning: "⚠ Validation failed — this output may be rejected by BNDRY Settings."

### Build mode pre-paste instructions

After the JSON block, always include these instructions prominently before the summary:

```
⚠ Before pasting:
1. Run Audit mode on this output — paste the JSON above back into this conversation with no other instructions.
2. Read the live schema from BNDRY Settings first and keep a copy: a paste replaces the whole schema, and every save creates a new revision.
3. Paste this custom field schema first, then the forms that map onto it, then run one Sync to entity per form on a non-production tenant.
4. Entities written under an older revision keep it. A field added or renamed later fails to sync to them with "unexpected additional properties" until someone selects Migrate on that entity's edit page (it keeps values whose group key, field key and type still match). Freeze keys before the first production sync and add fields only as additions.
5. If BNDRY rejects the schema after pasting, your previous schema is still active — nothing is lost.
```

### Build mode summary

After the pre-paste instructions, always include:

- Generation timestamp (e.g. `Generated: 2026-04-23T14:32Z`)
- The entity type and group structure
- **Structural field name corrections** (if any snake_case structural names were found and corrected to camelCase): list each one (e.g. `field_definitions` → `fieldDefinitions`). These are deterministic — the closed list of structural names is known and the correction is always correct.
- Any assumptions made (e.g. "I set `risk_score` as integer 1–10; say the word if you want floats")
- **An explicit list of fields left optional** — phrase it: "I left these fields optional (you didn't mark them required): X, Y, Z. Tell me if any should be required." Silent optional-ness is a common source of schema bugs.
- **Unsupported requests** — anything requested that couldn't be honoured, with alternatives: e.g. "You asked for 'must be 18 or older' on date of birth — date comparison rules don't exist. I left it as an optional date field. Use a `number` age field with `min`/`max` if you need validation."
- **Migration impact**: for an update, say whether any existing key was renamed, retyped or removed (it should be none) and how many entities hold values for it; additions only otherwise
- **Field map** (custom field to form input, with the form's step, name, gate and default) and the **paste order**
- **Fields that can go stale and how they are paired** (each gated value with its gate, and the group's last-completed date)
- Anything to double-check (regex patterns, option values, derived keys)

For schemas longer than ~100 lines, also save a `.json` file and present it: on claude.ai save to `/mnt/user-data/outputs/` and call `present_files`; in local runtimes (Claude Code, Claude Desktop) write it to a local folder such as `~/Downloads/` and give the user the path.

---

## Reference — Field Types and Output Rules

### Picking the field type

Pick the most specific type that fits. A user saying "phone number" should get `tel`, not `text`.

| User says... | Use this type |
|---|---|
| "name", "description", "note" (one-liner), "reference number", "ID" | `text` |
| "description" (long), "comments", "notes" (multi-line), "address block" | `textarea` |
| "age", "count", "score" | `number` (integer) |
| "amount" with cents, "percentage", "rate" | `number` with `"numberType": "NUMBER_TYPE_FLOAT"` |
| "email", "email address" | `email` |
| "phone", "phone number", "mobile", "telephone" | `tel` |
| "date", "DOB", "date of birth", "expiry date", "start date" | `date` |
| "yes or no" question | `radio` with options `yes` and `no` (never a bare `checkbox`: a form's "no" would write `true`) |
| "choose one", "pick one", "single select" with ≤3 options | `radio` |
| "dropdown", "pick one" with >3 options, long lists | `select` |
| "check all that apply", "multi-select", "tags" with ≤3 options | `checkbox` |
| "check all that apply", "multi-select" with >3 options | `select` (single-select dropdown — no multi-select dropdown exists in the schema; flag this trade-off to the user) |
| a tick-list where each tick is its own flag, gates a section, or is reported on separately | one bare `checkbox` (no options) per tick |
| "list of ...", "multiple ...", "one or more ..." | `repeater` |
| "upload", "attachment", "document", "file", "PDF/scan/image upload" | `file` |

If the user's description is ambiguous (e.g. "preferred contact method" — could be radio, select, or checkbox), **ask**.

> **Note on `select`:** the BNDRY JSON contract still uses `"select": {}` as the field type, but the app renders it as a FormKit `dropdown` input (popover-style, with `deselect`/`selectionRemovable` derived from whether the field is required) — not the native HTML `select`. Authors don't need to do anything different in the JSON; just be aware the runtime UX is the Pro dropdown.

### Inferring validation rules

#### Apply automatically (note in summary)

- `{ "required": {} }` — only if the user said "required", "mandatory", "must", or similar. Otherwise leave optional and note it.
- `{ "email": {} }` — always add on `email` fields.
- `{ "url": {} }` — always add on fields described as URLs (use `text` type — no URL field type exists). The rule is named `url` — **not** `pattern`, `regex`, or `uri`. Those names do not exist and the schema will reject them with `rules[N]: Invalid input`.

#### Apply only when the user asks

- `length`, `min`, `max`, `between` — only when the user gives explicit bounds.
- `matches` with a regex — only when the user provides or clearly describes a pattern. The rule is named `matches` — **not** `pattern` or `regex`. Put the regex between `/` delimiters in the `values` array. Confirm the regex back to the user.
- `alpha`, `alphanumeric`, `lowercase`, `uppercase`, character-set rules — only when explicitly requested.
- `is` / `not` — when the user gives a finite whitelist or blacklist.
- `starts_with` / `ends_with` — when explicitly mentioned.
- `confirm` — for "confirm password" / "confirm email" style paired fields.

#### Rules that don't exist — intercept and surface these proactively

When Build mode receives a request for any of the following, **surface it explicitly before generating output** — never silently omit the constraint or approximate it with a different rule:

- **No date comparison rules** — cannot enforce "must be at least 18", "date in the past", "date before/after X". Say: "Date comparison validation is not supported. Field `[name]` will be generated without that constraint — enforce this outside the schema." Suggest a `number` field with `min`/`max` as an alternative if age validation is needed.
- **No conditional logic** — the schema renders all fields in a group unconditionally. Say: "Conditional field rendering is not supported. All fields in a group always render." Suggest separate groups or app-level handling.
- **No cross-field validation other than `confirm`** — sum constraints, ratio checks, mutual exclusivity. Say: "Cross-field validation (beyond `confirm`) is not supported. Enforce this outside the schema."
- **No signatures, rich text, colour pickers, currency, country pickers** — these types don't exist in the schema. (File uploads *are* supported via the `file` type — see the File upload section.)

### Reading a CSV of field specs

Likely columns:

- `group` (optional) — group key or label
- `key` — stable field identifier (derive from `label` if missing: lowercase, non-word chars → `_`)
- `label` — user-facing label (required)
- `type` — infer from label if missing
- `required` — truthy/falsy
- `help_text` / `help` / `description` → `helpText`
- `options` — pipe- or comma-separated list for radio/select/checkbox
- `min` / `max` — note: `number.min`/`max` are rendering hints; `MinRule`/`MaxRule` are validation. A user saying "min 2 max 100" on a text field means `LengthRule`.
- `placeholder`

If columns are unfamiliar, ask before generating.

### Key derivation

Given a label like "Date of Birth":
1. Lowercase → `date of birth`
2. Replace non-word chars with `_` → `date_of_birth`
3. Collapse multiple `_` → `date_of_birth`
4. Trim leading/trailing `_`
5. If it starts with a digit, prefix with `f_` and warn the user

Keys must be ≤ 63 chars. Truncate and warn if longer.

**camelCase vs snake_case:** Field `key` values use `snake_case` (required by `^[a-z][a-z0-9_]*$`) — do not convert them. Only structural field names must be camelCase, and these are a closed list: `fieldDefinitions`, `helpText`, `numberType`, `minItems`, `maxItems`, `fieldDefinition`, `addLabel`, `characterSet`, `fieldKey`. If an operator-supplied schema uses snake_case structural names (e.g. `field_definitions`, `help_text`), correct them deterministically — there is no ambiguity.

### Label conventions

**Field labels, group labels, and option labels:** ask once which case to use and recommend **sentence case** ("Date of birth", "POI ID", "Loyalty tier", "Full-time", "5 star plus"), which is also the style reference's convention; use it if the user does not choose. Apply the same choice to option labels and to the forms. Keep proper nouns and acronyms as published ("AUSTRAC", "PEP screening"). The group label is the section heading on the entity page, so it should say what the values mean ("Most recent process review").

**`helpText` and `placeholder`:** Follow the BNDRY style reference at `references/bndry-style-reference.md`. Read it before writing any prose-bearing values. Key rules to apply: sentence case, Australian English (`-ise`, `-our`, `-re`), no full stops inside acronyms, single space after full stops, no banned filler phrases (`please note`, `in order to`, `utilise`, `leverage`).

**Don't echo the key back as the label.**

### Hard facts

- A group is a `key`, a `label` and `fieldDefinitions` (1 to 100 fields) and nothing else: no sub-groups, no description. Up to 20 groups per entity type. The group label is the section heading on the entity page.
- Key `^[a-z][a-z0-9_]*$` at most 63 characters (groups and fields). Label 1 to 255 characters. `helpText` at most 500. At most 20 rules per field. Radio and select 1 to 100 options; checkbox 0 to 100 (a checkbox with no options is a single true/false flag); option value and label 1 to 255.
- `number` is an **integer** unless `"numberType": "NUMBER_TYPE_FLOAT"`; a decimal sent to an integer field fails the whole entity save, not just that field.
- A `required` rule makes the **whole group required** at the root of the entity's custom field values, so avoid rules on any field a form writes.
- `null` is accepted for a non-required field when written through the API. A field left blank in the app is removed from the stored values, key and all.
- The schema has no conditional fields, no cross-field rules, no date comparison rules and no currency type; the form carries those.
- `select` renders as the Pro dropdown (see the note under "Picking the field type").

### Revisions and migration

Every save of the schema replaces the whole schema and creates a new **revision**. An entity written under a revision is pinned to it, and the backend validates later writes against the revision the entity carries and rejects unknown group or field keys. So:

- A field added in a later revision fails to sync to an entity pinned to an older one (`unexpected additional properties`), and so does a renamed or removed key.
- Re-saving the old JSON creates yet another revision; it does not unpin anything.
- The entity edit page shows "Outdated Custom Field Schema in Use" with a **Migrate** button. It keeps values whose group key, field key and type still exist in the latest schema, drops the rest, and pins the entity to the latest revision. The page asks the user to review the changes before saving. There is no bulk path in the UI.

Therefore: freeze keys before the first production sync; add fields only as additions; never rename a key or change a type; treat any removal as a migration and count the entities that hold values first; read the live schema before pasting; save the custom field schema before the forms that map onto it.

### Mapped process group (template)

[templates/process-group.json](templates/process-group.json) is a worked group for a repeating process (a periodic review, a monitoring investigation): last completed date, completed by, outcome, follow-up required, next review date and one flag per next step. [templates/process-group.form.json](templates/process-group.form.json) is the matching form with every `meta.entityField` already set, the gate as a radio, the ticks defaulting to `false`, and the sync reminder callout. Both pass `validate_custom_fields.py` and `check_form_field_mapping.py`; copy them and rename, never reuse the keys blindly.

### Output shape

The BNDRY Settings UI textbox expects **just the inner schema**:

```json
{
  "groups": [ ... ]
}
```

No outer wrapper. No `name` field. No `schema` key.

Only wrap in `{ "name": ..., "schema": { ... } }` if the user explicitly says they're calling the API directly:

```json
{
  "name": "tenants/{tenant}/customFieldSettings/{individual|company|trust}",
  "schema": {
    "groups": [ ... ]
  }
}
```

`json_schema`, `revision`, `create_time`, `update_time` are `OUTPUT_ONLY` — never emit these.

### Worked example

```json
{
  "groups": [
    {
      "key": "custom",
      "label": "Custom fields",
      "fieldDefinitions": [
        {
          "key": "full_name",
          "label": "Full name",
          "rules": [
            { "required": {} },
            { "length": { "min": 2, "max": 100 } }
          ],
          "text": { "placeholder": "e.g. Jane Smith" }
        },
        {
          "key": "age",
          "label": "Age",
          "rules": [{ "between": { "min": 0, "max": 120 } }],
          "number": { "min": 0, "max": 120, "numberType": "NUMBER_TYPE_INTEGER" }
        },
        {
          "key": "preferred_contact",
          "label": "Preferred contact method",
          "rules": [{ "required": {} }],
          "radio": {
            "options": [
              { "value": "email", "label": "Email" },
              { "value": "phone", "label": "Phone" },
              { "value": "post", "label": "Post" }
            ]
          }
        }
      ]
    }
  ]
}
```

### Repeater

`RepeaterFieldDefinition` wraps an array of child fields under `fieldDefinitions` (plural). Each repeater entry contains the same set of child fields. Nested repeaters are forbidden — no child in `fieldDefinitions` may itself be a `repeater`. Child `key` values must be unique within the repeater. Up to 100 child fields per repeater; `minItems` and `maxItems` are each in 0–100.

**Single-field repeater** — for a flat list of one value per entry:

```json
{
  "key": "aliases",
  "label": "Known aliases",
  "repeater": {
    "fieldDefinitions": [
      {
        "key": "alias",
        "label": "Alias",
        "text": {}
      }
    ],
    "minItems": 0,
    "maxItems": 10,
    "draggable": true,
    "addLabel": "+ Add alias"
  }
}
```

**Group repeater** — for repeating sub-forms where each entry has multiple named fields (e.g. "a list of beneficial owners with name and percentage", "a repeater for address with street, suburb, state, postcode"):

```json
{
  "key": "beneficial_owners",
  "label": "Beneficial owners",
  "repeater": {
    "fieldDefinitions": [
      { "key": "full_name", "label": "Full name", "text": {} },
      {
        "key": "ownership_percentage",
        "label": "Ownership %",
        "rules": [{ "between": { "min": 0, "max": 100 } }],
        "number": { "min": 0, "max": 100, "numberType": "NUMBER_TYPE_FLOAT" }
      },
      { "key": "date_acquired", "label": "Date acquired", "date": {} }
    ],
    "minItems": 1,
    "maxItems": 20,
    "draggable": true,
    "addLabel": "+ Add owner"
  }
}
```

When you see a request describing repeated sub-forms ("a repeater for X with fields A, B, C…"; "a list of entries each with…"; "repeated sections where each entry has…"), generate a single group repeater. Do **not** split into multiple single-child repeaters — that pattern is no longer required.

If the operator's request would require nesting (a child field that is itself a repeater), halt and explain: nested repeaters remain forbidden. Suggest flattening the structure or modelling the inner list as a separate top-level repeater referencing the parent via a key field.

### File upload

`FileFieldDefinition` (`file` type branch) handles file uploads. Configuration:

- `accept` — optional array of allowed extensions, each starting with `.`. Supported set is fixed: `.doc`, `.docx`, `.ppt`, `.pptx`, `.xls`, `.xlsx`, `.csv`, `.txt`, `.odt`, `.ods`, `.odp`, `.pdf`, `.jpg`, `.jpeg`, `.png`, `.json`. Omit `accept` to allow any of the supported types. Up to 40 entries.
- `multiple` — bool. The schema default is `false`, but **this skill defaults to `true`** when generating file fields: custom field uploads are typically evidence-gathering (attachments, scans, screenshots) where a single entry frequently needs more than one file, and the cost of being wrong in the other direction (operator can't add a second file) is higher than the cost of being wrong here (operator uploads only one file anyway). Emit `"multiple": true` unless the operator explicitly says "one file only" / "single file" / "max one attachment", in which case emit `"multiple": false` and note it in the summary.

Map operator wording to `accept`:

- "PDF only" → `[".pdf"]`
- "Word documents" → `[".doc", ".docx"]`
- "spreadsheets" → `[".xls", ".xlsx", ".csv", ".ods"]`
- "images" → `[".jpg", ".jpeg", ".png"]`

If the operator names an unsupported type (e.g. `.heic`, `.zip`, `.mp4`), surface this before generating: "BNDRY only accepts the following file types: …. I'll omit `[unsupported]` from `accept` — if you need it, contact BNDRY to request additional types be supported."

Minimal example:

```json
{
  "key": "supporting_documents",
  "label": "Supporting documents",
  "file": {
    "accept": [".pdf", ".doc", ".docx"],
    "multiple": true
  }
}
```

Files attached to custom field uploads appear on the entity profile alongside the rest of the custom field group.

**Single-file limit:** there is no separate "max one file" config. Setting `multiple: false` (or omitting the field — schema default is false) caps the value at one file — the validator enforces this. If an operator asks "can I limit to one file", the answer is `"multiple": false`.

**Stored value shape (for context, not part of schema generation):** file fields persist as objects of the form `{ "name": "<original filename>", "resource": "files/<id>" }`. The schema generator only emits the field definition; values are produced by the upload flow. Mention this only if an operator asks how uploaded files are stored or referenced.

---

## Known rejection causes

| Failure | Cause | Fix |
|---|---|---|
| `groups: Invalid input` at root | Schema wrapped in `{ "name": ..., "schema": { ... } }` — Settings UI wants `{ "groups": [...] }` at root | Remove the outer wrapper |
| `groups[N].fieldDefinitions[M]: Invalid input` on every field with a structural key | `snake_case` structural field names (`help_text`, `field_definitions`, etc.) instead of camelCase | Rename to camelCase — see build checklist |
| `groups[N].fieldDefinitions[M]: Invalid input` on a specific field | Field missing a type branch, or has zero options (radio/select), or key fails regex | Add the missing type `{}`, add options, or fix the key |
| `groups[N].fieldDefinitions[M].rules[K]: Invalid input` | Rule name doesn't exist in the schema. Common invented names: `pattern`, `regex`, `uri`, `http`, `numeric` (use `number` type), `date_after`, `date_before`. | Replace with the real rule name. URL → `url`. Regex → `matches` with `values: ["/regex/"]`. Date comparisons don't exist — drop the rule and enforce at app level. If unsure, remove the rule rather than guessing. |
| Schema accepted but field never renders | Attempted conditional logic — not supported; all fields in a group always render | Remove conditional logic; split into separate groups or handle at app level |
| Schema accepted but validation never triggers | Used a date comparison rule — these don't exist | Remove the rule; use a `number` age field with `min`/`max` instead |
| Schema accepted but cross-field rule silently ignored | Cross-field validation other than `confirm` — not supported | Remove the rule; handle at app level |
| Repeater always requires at least N entries unexpectedly | `minItems` set higher than intended | Review `minItems` vs `maxItems` |
| The whole entity save fails when a form syncs a decimal | The destination `number` field is an integer | Set `"numberType": "NUMBER_TYPE_FLOAT"` |
| Sync fails with `unexpected additional properties` | The entity is pinned to an older revision that lacks the new or renamed key | Select Migrate on the entity's edit page; avoid renames |
| Sync fails for entities that have no value in the group | A `required` rule on a field in the group makes the whole group required | Remove the rule; keep the field optional |
| A mapped answer is skipped at sync | The form's option value differs from the custom field's option value, or the types are incompatible | Make the option values identical (lowercase); see the type matrix in form-field-mapping.md |
| A Yes/No question writes `true` for "No" | The field is a bare `checkbox` | Use a `radio` with `yes` and `no` |
