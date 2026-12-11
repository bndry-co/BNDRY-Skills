# Designing forms and custom fields together

A form can write its answers onto the entity's custom fields through a manual **Sync to entity** step.
The mapping lives in the form (`meta.entityField`); the target shape lives in the custom field schema.
They must be designed and changed together. Build them in one pass, so the mapping is baked in from
the start instead of retrofitted. This file is identical in the `bndry-formkit-schema` and
`bndry-custom-fields-schema` skills.

Facts below were checked against the BNDRY app's mapping and sync behaviour, the form editor's lint
and the custom field definitions and, for the type matrix, by running the app's own sync code on sample
answers (as of December 2026). Anything marked *judgement* is a recommendation, not a platform fact.

## 1. Joint workflow

Do not write JSON until step 5.

1. **Purpose per answer.** For each answer the customer wants on the entity, ask: will they filter or
   report on it, read it in a CEL risk rule, or show it on the profile? An answer that is none of
   these stays form-only.
2. **Target.** Native entity field first (section 3), then a custom field. Never create a custom field
   for data the entity already holds natively. Age is derived from birth date, not stored.
3. **One form, one group.** A group is the unit of a sync. Its label is the section heading on the
   entity page, so it should say what the values mean (for example "Most recent <process>").
4. **Write a field map before any JSON** (section 9): one row per mapped answer, covering the custom
   field (group, key, type, label, options) and the form input (step, name, input type, gate,
   default).
5. **Design freshness** (section 6): map the gate of any gated answer too, and give each group a
   "last completed" date.
6. **Write both files in the same pass.** Custom field schema first (so the paths exist), then the
   form with `meta` on each mapped input as you write it, never afterwards.
7. **Check** (section 10).
8. **Release order:** custom field schema, then forms, then a non-production sync test, then
   production. Freeze keys before the first production sync (section 7).

## 2. Mapping contract

**Format.** On the input node: `"meta": {"entityField": "<path>"}`. A top-level `entityField` key is
read as a fallback but leaks onto the DOM as an attribute. `entityFieldKey` is only for pinning a
registration type.

**Paths.**

- Custom field: `customFieldValues.<group_key>.<field_key>`. Both parts are schema keys, not labels.
- Native: scalars, enums, dates and scalar lists, for example `individual.occupation`,
  `individual.birthDate`, `individual.gender`, `individual.residenceCountry`, `company.industry`,
  `contactInfo.emailAddress`, `displayName`. The field catalog also has registration and
  contact collections. Read the live list from the mapping control in the form editor instead of
  copying it here.
- Valid roots are `individual`, `company`, `trust`, `contactInfo`, `registration`, `externalIds`,
  `annotations`, `customFieldValues` and `displayName`. Risk details, tags, relationships, `name`,
  `etag`, timestamps and `customFieldSettingRevision` cannot be mapped.

**Type compatibility** (what Sync writes for a form answer, by custom field type). A bare checkbox is
a custom `checkbox` with no options; a checkbox with options is a list. "Skipped" means dropped and
shown in the sync preview. "Fails save" means the backend rejects the whole entity update.

| Form input | text / textarea | number | date | radio / select | bare checkbox | checkbox with options |
|---|---|---|---|---|---|---|
| text, textarea, email, tel, url | as typed | numeric text ok, else skipped | date-like text ok; **numeric text such as `5` becomes a wrong date** | option value only (exact, then trimmed and case-insensitive), else skipped | **any non-empty text becomes `true`** | split on commas; every item must match an option or the whole field is skipped |
| number, currency | stringified | ok; decimals into an integer field **fail the save** | skipped | only if an option value is that number | `0` is `false`, any other number `true` | skipped |
| datepicker | ISO date string | skipped | ok; time dropped | skipped | any date becomes `true` | skipped |
| radio, select, dropdown (single) | the value | numeric option values only | skipped unless numeric (then a **wrong date**) | ok when values align | **any value becomes `true`; `yes` and `no` both write `true`** | a one-item list, if the value matches an option |
| one checkbox | `"true"` or `"false"` | `1` or `0` | skipped | skipped | ok, one to one | skipped |
| checkbox group, dropdown `multiple` | comma-joined | skipped | skipped | skipped | any selection becomes `true` | ok if every item matches an option, else the whole field is skipped |
| file, signature, computed `$el` display | not mappable | | | | | |
| direct child of a repeater | rows joined with commas into a text field only | skipped | skipped | skipped | skipped | skipped |

Blank answers (`""`, nothing selected, an empty list) are skipped as empty. A custom `file` or
`repeater` field is not offered as a sync target.

**Option alignment.** Custom `radio` / `select` / `checkbox` option **values** and form option values
must be identical strings. The app matches exactly, then trimmed and case-insensitive, and nothing
else (no synonyms, plurals or labels). Use lowercase on both sides. A form option the custom field
lacks is skipped at sync; a custom option no form can send is harmless. When a list is reused across
forms, define it once in the field map and emit it everywhere.

**Recipes.**

- *Yes/No gate:* form `radio` (`yes` / `no`, default `"no"` or `required`) to a custom `radio` with
  the same two values. Never a bare checkbox, which turns `no` into `true`.
- *Tick-list of actions where each tick opens a section:* one form `checkbox` per action
  (`"value": false`) to one bare custom `checkbox` per action.
- *Pick one of N:* form `dropdown` / `select` / `radio` to a custom `select` (more than 3 options) or
  `radio`, identical values. "Other" free text stays form-only unless you add a custom `text`.
- *Pick many, nothing gated:* checkbox group or dropdown `multiple` to a custom `checkbox` with
  options.
- *Date:* `datepicker` to custom `date`. A date and time picker keeps only the date. Never map
  free text or a numeric option to a date.
- *Amount:* `currency` to custom `number` with `NUMBER_TYPE_FLOAT`. Counts: integer.
- *Free text:* `text` / `textarea` to custom `text` / `textarea`.

**Cardinality.** One input writes one field. Two inputs on one destination: the last wins (the editor
warns `duplicate-target`). Two forms on one field: the later sync overwrites. Keep **one writer per
field**. Avoid repeaters for mapped values.

**Rules on mapped custom fields.** Avoid `rules` (especially `required`) on any custom field a form
writes. Coercion does not pre-check rules, so a value that breaks one fails the whole entity save. A
`required` rule also makes the whole group required at the root, so a sync from one form fails for
entities without that group.

## 3. Native entity fields (do not duplicate as custom fields)

Occupation, employer, birth date, nationality, citizenship, residence country, gender, names, company
and trust type, industry, contact lists, registrations (ABN/ACN), addresses, external IDs. Risk
rating, status and tags are not form-mappable. Before proposing a custom field, also check the
entity's annotations (`annotations.<key>`), which take free-form string values.

## 4. Naming

- **Group key:** process area, lowercase snake case, short. One group per form. *Judgement.*
- **Field key:** noun-first lowercase snake case, at most 63 characters, unique within the group,
  **stable once synced**. Not derived from the label. *Judgement.*
- **Field label:** must stand alone, because it may be shown without its group. Carry the process in
  the label ("Review follow-up required", not "Follow-up required"). *Judgement.*
- **Option values:** human-readable lowercase. CEL rules compare values, and values fed to `int()` must
  be integer text.
- **Label case:** ask once at planning (default sentence case) and apply it to both files.

## 5. Limits (custom field schema)

20 groups per entity type; 1 to 100 fields per group; key `^[a-z][a-z0-9_]*$`, at most 63 characters;
label 1 to 255; `helpText` at most 500; at most 20 rules per field; radio and select 1 to 100 options
(checkbox 0 to 100); option value and label 1 to 255; no sub-groups (a group is a key, a label and
fields); repeaters cannot nest. A number is an integer unless `number_type` is `NUMBER_TYPE_FLOAT`.
The group label is the only heading text.

## 6. Keeping synced values fresh

Facts: Sync reads the form's saved answers, so it is off while there are unsaved edits. It compares
each mapped answer with the entity and sorts it: Fill (the entity has no value), Unchanged, Overwrite
(the form has a different answer: the user must choose Keep current or Use new) or No answer (the entity has a value and the
form has none, because the answer is blank, untouched or hidden). A No answer value is kept
unless the user chooses Clear, so a blank or hidden answer never clears on its own, but the preview
lists it. `false` and `0` count as answers. Sync is manual and has no recency check, so syncing an
older form later offers to overwrite newer values. No form design is needed to make a blank or
hidden answer visible to the user; the points below cover what the preview cannot tell them.

1. **Gate radios:** a Yes/No gate is still a radio, never a bare checkbox (section 2). A default of
   `"no"` or `required` keeps the answer from being left blank, but nothing depends on it for
   freshness.
2. **Dependent dates, numbers, text and selects behind a gate:** when the gate is `no` the value is
   hidden, so it shows under No answer and is kept. Map the gate too, say in the label or the
   schema notes that the value is only current when the gate is `yes`, and require every filter or
   rule that reads the value to read the gate and the group's last-completed date as well.
   *Judgement.*
3. **Recency:** give each mapped group one required "last completed" date, mapped to a custom date.
4. **In-flight forms keep their snapshot** of the template (layout, defaults, conditions); only
   mapping edits are read live at sync time.
5. **Remind the user to save, then sync.** Sync appears only with the entity-mapping feature flag and
   an entity-writer role. A reminder callout cannot detect or enforce it.
6. **Computed values cannot be stored through a form.** To get a score or rating onto the entity, use
   a plain input staff fill in, or compute it outside the form (a CEL rule or a script).

## 7. Schema revisions

Every save of the custom field schema creates a new revision and replaces the whole schema. Every
entity write pins the entity to a revision and validates against it, rejecting unknown group and
field keys. The sync sends back the freshly fetched entity, revision included, so:

- a field added in a later revision fails to sync to an entity pinned to an older one
  (`unexpected additional properties`);
- renaming or removing a group or field strands existing values the same way;
- re-saving the old JSON creates yet another revision and unpins nothing;
- the entity edit page shows "Outdated Custom Field Schema in Use" with a **Migrate** button that
  keeps values whose group key, field key and type still exist, drops the rest, and pins to the
  latest revision. There is no bulk path in the UI.

Therefore: freeze keys before the first production sync, add new fields only as additions, never
rename a key or change a field's type, treat removal as a migration, count entities with values before
any destructive change, and read the live schema before pasting (a paste replaces everything).

## 8. What cannot be mapped

Repeaters (except text-shaped aggregation), files, signatures, computed `$el` displays, anything
nested in a repeater row, risk details, a whole postal address (only its members), relationships,
tags. On the custom field side: no conditional fields, no cross-field rules, no date comparison rules,
no sub-groups, no currency type.

## 9. Field map (single source of truth)

One row per mapped answer. Suggested columns:

`entity_type, group_key, group_label, field_key, field_label, custom_type, number_type,
options (value|value), form_file, step, form_name, form_input, gate_name, default, required_in_form`

Generate the custom field schema and the `meta` on each form input from this one table so they cannot
drift. Keep an old-to-new path table whenever keys change.

## 10. Verification

Run all four; none of them replaces another.

1. `validate_schema.py <form>`: structure, layout and the editor's lint rules.
2. `check_form_field_mapping.py --fields <custom-fields.json> <forms...>` (stdlib Python, in the form
   skill's `scripts/`): the two-way mapping check below.
3. The app's own editor lint and mapping check on the pasted form (the form editor shows both), and a
   Sync dry run on a non-production tenant: save the schema, then the forms, sync once per form, then
   sync a second, different answer set for the same entity (the preview should list the differing and
   missing values).
4. Search CEL risk rules and saved reports for any path you changed.

**What the two-way check covers, and why it exists.** The app's mapping check does not flag an unknown
destination (a typo in a path is silently skipped at sync), a multi-select mapped to a single-valued
field, or a decimal mapped to an integer custom field. The
checker flags: every destination that is missing from the custom field schema; every custom field with
no writing input or with more than one; types and option values that are incompatible (section 2);
decimals into an integer field; a yes/no radio mapped to a bare checkbox; a free-text or numeric-option
source mapped to a date; a `required` rule on a mapped field; and a conditional mapped field whose gate is not mapped. Treat every finding as a defect until
explained.
