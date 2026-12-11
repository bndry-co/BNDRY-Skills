---
name: bndry-formkit-schema
description: Use when building, editing, or auditing FormKit JSON schemas for BNDRY, including mapping form answers onto entity custom fields. Covers multi-step form structure, expression syntax, conditional fields, computed displays, entity mapping, styling, and known failure modes.
argument-hint: "[file-path] [--audit]"
---

# BNDRY FormKit Schema

A bad schema will brick the BNDRY app with no graceful failure. Follow every rule in this guide.

Before building anything, review the official FormKit docs: [Schema](https://formkit.com/essentials/schema), [Inputs](https://formkit.com/inputs), [Multi-Step](https://formkit.com/plugins/multi-step), and [Expressions](https://formkit.com/essentials/schema#expressions). BNDRY uses standard FormKit with no custom expression engine.

---

## FormKit fundamentals

FormKit is a node tree: inputs, forms, groups and lists are all nodes with value, props, state, validation and plugins. `form` is the submission boundary, `group` an object collector, `list` an array collector, `input` the leaf. Prefer declarative props, validation rules and schema over event handlers: FormKit already collects and reconciles state.

BNDRY's form rendering is Vue-based, so use the Vue flavour of the docs. Schemas are stored against the form definition and rendered dynamically by the app; the JSON you author is the source of truth for layout and field configuration. BNDRY uses standard FormKit with no custom expression engine.

Fetch Vue-flavoured docs as `https://formkit.com/<page>.vue.md`. Start with `/inputs/<type>` for the input in hand, then `/essentials/schema`, `/essentials/validation`, `/essentials/styling` or `/plugins/multi-step`. The full route index is [references/docs-index.md](references/docs-index.md).

---

## 1. Parse Arguments and Determine Mode

Interpret `$ARGUMENTS` to determine the workflow:

- **File path** (e.g., `schemas/intake.json`) → **Edit mode** — read the file, apply changes per user request
- **`--audit`** (with optional file path) → **Audit mode** — validate existing schema against all rules, report violations
- **No arguments / description only** → **Build mode** — generate a new schema from scratch
- **Pasted JSON in conversation** → **Edit mode** — treat inline JSON as the schema to modify

If a file path is given, read it immediately with the Read tool.

---

## 2. Planning Phase (all modes)

Before writing any JSON:

- Confirm the form's steps, fields per step, conditional logic, and any computed outputs. If requirements are ambiguous, **ask clarifying questions**.
- If editing, read the existing schema and identify what needs to change.
- **Decide where every answer lands.** Check the entity first: don't add fields for data BNDRY already holds. For an answer the customer wants on the entity, design the form and the custom field together: read [references/form-field-mapping.md](references/form-field-mapping.md), write the field map, and use the `bndry-custom-fields-schema` skill for the custom field side. Add `meta.entityField` to each mapped input as you write it, not afterwards.
- If a CEL risk rule will read an answer, plan it with the rule (see the `cel-risk-rating` skill): custom field values reach the entity only through a manual Sync to entity step.
- **Ask once** which case labels use (field, option, step labels and headings) and which deliverable this is (a shared library schema or one tenant's own form; see Australian Defaults). Recommend sentence case; use it if the user does not choose. Apply the choice to the custom fields too.
- If scoring or rating is involved, confirm scale, number of factors, and band thresholds upfront: changing them later means rewriting every computed expression. Rating labels come from the tenant's configured levels, not invented ones.

---

## 3. Build / Edit Phase

- For new schemas, start from [multi-step-skeleton.json](templates/multi-step-skeleton.json)
- Apply all rules from the Reference section below, tracking progress against the Rules Checklist
- **Before delivering**, write the JSON to a file and run the mechanical validator (it includes the form editor's lint rules); fix every CRASH and BUG finding:

```
python3 scripts/validate_schema.py <schema.json>
python3 scripts/check_form_field_mapping.py --fields <custom-fields.json> <schema.json> [<more forms>]
```

The second command applies when the form maps answers onto custom fields. Reusable snippets, each with its mapping line and matching custom field JSON, are in `templates/snippets/` (see Snippets).

### Rules Checklist (all modes)

One checklist drives both build and audit. In **build/edit mode**, copy it as a progress tracker and tick items off as you work. In **audit mode**, evaluate every item against the schema (see §4).

Items tagged **[auto]** are verified mechanically by [scripts/validate_schema.py](scripts/validate_schema.py) — run it rather than eyeballing them (but don't write violations in the first place). Untagged items are judgement calls the script can't make. The Reference section below holds the full explanation and fix for every item.

**Process (build mode):**

- [ ] Checked references/bndry-theme-reference.md — theme behaviour, safe classes, available inputs and plugin behaviour
- [ ] Field map written for every answer that lands on the entity (see [form-field-mapping.md](references/form-field-mapping.md)); label case and deliverable type decided

**A. App crash:**

- [ ] Schema parses as valid JSON [auto]
- [ ] Schema root is a JSON array `[ ... ]`, not an object — the proto's `nodes` field is `google.protobuf.ListValue`; an object root fails the save client-side [auto]
- [ ] Computed displays use `$el` divs — no `$formkit` input with a computed `value` expression (infinite re-render) [auto]
- [ ] No method chaining after `.value` (`.includes()`, `.length`, `.trim()`) [auto]
- [ ] `children` expressions start with `$:` prefix [auto]

**B. Silent bugs:**

- [ ] All fields have `name` [auto]
- [ ] All `$get()`-referenced fields have `id` [auto]
- [ ] `id` equals `name` on every field that has both [auto]
- [ ] No field `name` matches any step `name` in the same form [auto]
- [ ] No duplicate field `name` values within the same step [auto]
- [ ] Multi-step root has a stable `name` property (prevents hydration key mismatch on reload) [auto]
- [ ] Expressions use only `$get(id).value` (no `$field_name`) [auto]
- [ ] No `|| 0` fallbacks in `children` expressions (causes literal text rendering) [auto]
- [ ] Select arithmetic uses `* 1` cast; scoring selects have default `value: "0"` to prevent NaN [auto: missing default]
- [ ] Conditional nodes have `key`; all `$formkit` children inside conditional `$el` wrapper divs have their own `key` [auto]
- [ ] No checkbox groups used as conditional triggers — `radio` for a single Yes/No gate; one single-checkbox field per option for a "select all that apply" checklist where each option gates its own section [auto]
- [ ] Single checkbox conditionals use `=== true` (boolean), not `=== 'true'` or `=== 'yes'` [auto]
- [ ] Whole-topic conditionals put `if` (and `key`) on the `$formkit: "step"` node itself — never a step whose entire content is conditional wrappers (leaves a stub step in the progress bar)
- [ ] No separate sibling `checkbox`/`radio` gating an "Other — specify" field — fold "Other" into the parent group's `options` array, or render the specify field unconditionally
- [ ] No `$get()` inside repeater children (resolves at form scope, not row scope) [auto]
- [ ] No `validation` property on repeater nodes — FormKit ignores it; use `min: 1` [auto]
- [ ] No curly-brace quantifiers or pipe `|` alternation in `matches` regex patterns [auto]
- [ ] No `required` where it should be conditional — gate the field behind an `if` (and mark it required there) or make it optional. Never `required` an identifier only some entity types have (e.g. ACN on a form that allows sole traders)

**C. Input types / Australian defaults:**

- [ ] Phone fields use `$formkit: "tel"` (not `"text"`)
- [ ] Date-only fields use `$formkit: "datepicker"` (not native `"date"` [auto]) with standard config (clearable, format.date long, overlay, pickerOnly, sequence day)
- [ ] Date+time datepickers use `format.time: "short"` — `"2-digit"` makes the field completely non-interactive [auto]
- [ ] No hardcoded `maxDate`/`minDate` used as age gates — age-based validation belongs in application logic
- [ ] Currency fields use `$formkit: "currency"` with `currency: "AUD"`, `displayLocale: "en-AU"`, `decimals: 2`, `minDecimals: 2`, `min: 0` [auto: AUD/locale/minDecimals]
- [ ] File fields default to `multiple: true` (omit only when explicitly single-file); `accept` set and within the plugin's supported list [auto]; no manual fileExt/fileSize/fileUpload in the validation string [auto]
- [ ] `dropdown` used by default for picklists, with `deselect: !required`, `selectionRemovable: !required`, `popover: true`; `select` only for scoring fields or other narrow special cases
- [ ] `$formkit: "signature"` fields have `outerClass: "!col-span-2"` and are not inside a repeater [auto]

**D. Layout / configuration:**

- [ ] Multi-step root has `tab-style: "progress"`, `outerClass`/`wrapperClass` set to `"!max-w-none"` (no `!w-full`), and no `allow-incomplete` property [auto] — it is allowed temporarily on the root for local testing (lets steps advance without passing validation), and the validator blocks it so it can't be deployed
- [ ] If the progress bar is hidden (`tabsClass: "!hidden"`), confirmed with BNDRY that the `!hidden` utility is enabled for schemas AND every step has its own `$el` h2 heading as first child
- [ ] No non-standard utility class used — only classes BNDRY has compiled into its stylesheet have any effect (see references/bndry-theme-reference.md for the safe set); anything else silently does nothing
- [ ] Every step has `stepInnerClass: "grid grid-cols-2 gap-4"` [auto]
- [ ] Every `$formkit` direct step child has `outerClass: "!col-span-2"` or `"!col-span-1"` [auto]
- [ ] Every `$el` direct step child (including conditional div wrappers) has `!col-span-2` in `attrs.class` [auto]
- [ ] No layout-only `$el` div wrappers, grid class or not — including the whole form wrapped in one outer div (use `!col-span-1` pairs on children directly, or a proper `step`)
- [ ] Repeaters have `outerClass: "!max-w-none !col-span-2"` [auto]; repeaters with short-field children have `contentClass: "grid grid-cols-2 gap-4"`
- [ ] All `$el` h2 and h3 elements use `!block` (not `!inline-flex`) [auto]
- [ ] At most one h3 heading per step by default; no "Section N" numbered headings [auto]; distinct topics live in separate steps (see Steps vs sections guidance)
- [ ] Required fields with long question/sentence labels override via `validationMessages: { "required": "This question is required" }` (short noun labels keep the default)

**E. Theme compatibility** (cross-reference [references/bndry-theme-reference.md](references/bndry-theme-reference.md)):

- [ ] `outerClass` on `$formkit` fields contains only `!col-span-1` or `!col-span-2` — no `!max-w-none` (theme's global outer already applies it [auto]); other classes risk conflicting with the theme
- [ ] `$el` heading classes use the same colour tokens as the theme's label section — no arbitrary colours
- [ ] No redundant `block` alongside `!block` [auto]
- [ ] No section-level class overrides (labelClass, inputClass, wrapperClass) that duplicate what the theme already applies

**F. Content / cosmetic:**

- [ ] No inline `style` attributes [auto]; no custom colours or backgrounds on `$formkit` nodes; schema works in both light and dark mode
- [ ] `$el` headings have standard heading classes; intro text divs have `mb-4 !col-span-2`; adjacent headings have `mt-2` on the second
- [ ] No empty/dead `$el` divs or remnant markup [auto]
- [ ] Intro/instructional text is concise and consistent with other schemas
- [ ] Shared library schemas: no club/venue/brand-specific names in labels, option values, help text or placeholders (use placeholders such as "the venue"). A tenant's own form keeps its real names; ask which deliverable it is before changing anything
- [ ] "player"/"gaming" terminology, never "gambler"/"gambling" (unless quoting legislation verbatim)
- [ ] Prose-bearing fields follow the style rules in Australian Defaults, and labels use the case agreed at planning (default sentence case) consistently, in the custom fields too
- [ ] Validation rules applied where the requirements call for them
- [ ] Callouts use `alert alert-warning` with text inside nested `$el` nodes (see Information callouts)

**G. Entity mapping** (only when the form maps answers onto entity fields):

- [ ] Every mapped input has `meta.entityField` (not a top-level key), a path that exists in the custom field schema, and one writer per destination [auto: editor-lint roots; `check_form_field_mapping.py` for the rest]
- [ ] Form option values equal the custom field option values (lowercase), and input and field types are compatible per the type matrix [`check_form_field_mapping.py`]
- [ ] A Yes/No gate is a `radio` mapped to a custom `radio`, never a bare checkbox; the gate of a mapped conditional answer is mapped too
- [ ] Decimals map to a `NUMBER_TYPE_FLOAT` field; free text and numeric options never map to a date; a multi-select maps to a checkbox-with-options field, never a single value [`check_form_field_mapping.py`]
- [ ] Each mapped group has a required "last completed" date, and the form carries the sync reminder callout (templates/snippets/sync-reminder-callout.json)
- [ ] `check_form_field_mapping.py` reports no errors and every warning is explained

---

## 4. Audit Phase (audit mode only)

1. **Run the mechanical validator first** — it covers every item tagged [auto] in the Rules Checklist (§3) and reports severity, location, and fix for each finding:

   ```
   python3 scripts/validate_schema.py <schema.json>
   ```

   Include its findings in the report verbatim. Do not re-derive them by eye, and do not skip the script — eyeballing is exactly where these checks get missed.

   For a form that maps answers onto custom fields, also run `python3 scripts/check_form_field_mapping.py --fields <custom-fields.json> <schema.json>` and report its findings under group G.

2. **Walk the untagged checklist items** (§3) manually — these are the judgement calls: theme cross-referencing against references/bndry-theme-reference.md, steps-vs-sections structure, conditional-`required` traps, content and terminology.
3. **For each violation found, report:**
   - **Rule violated**
   - **Location** in schema (field name / JSON path)
   - **Severity**: checklist group — A app crash, B silent bug, C input type, D layout, E theme, F cosmetic
   - **Fix**: specific remediation (the Reference section below holds the full fix for every rule)

---

## 5. Output

- **Build mode**: Output the complete JSON schema, ready to paste into BNDRY
- **Edit mode**: Apply edits to the file using the Edit tool (or output the modified JSON if working with pasted content)
- **Audit mode**: Output a findings report grouped by severity

---

## Reference — Rules

### Form Skeleton

Every BNDRY form uses the multi-step skeleton ([multi-step-skeleton.json](templates/multi-step-skeleton.json)), **including a one-step form**: a `multi-step` node wrapping one `step` with `tabsClass: "!hidden"`, never a bare `$formkit: "form"` or a hand-rolled grid `div`. Skipping it breaks full-width rendering, `stepInnerClass` grid placement and the read-only Form Summary. (The skeleton's heading colour tokens were verified against the theme's label tokens as of June 2026; if they have since diverged, references/bndry-theme-reference.md is authoritative.)

**The schema root must be a JSON array** (`[ ... ]`), even for a single multi-step node: BNDRY stores the schema as a list of nodes and only accepts an array root. An object root is rejected before the request reaches the server, and the user sees only a generic "Error creating form" toast.

On the multi-step root set `tab-style: "progress"` (the theme's step dots and connectors only activate with it), `outerClass: "!max-w-none"` and `wrapperClass: "!max-w-none"` directly (not via `sections-schema`, which does not override the theme). Each step needs a `name` and a short `label`.

**Hiding the progress/tab bar.** On long forms the step labels squish together, and a single-step form has nothing to show progress through. Hide the bar with `tabsClass: "!hidden"` on the multi-step root (the prev/next buttons are separate sections and stay). It only works if the `!hidden` utility is enabled for schemas in your BNDRY environment (see Runtime utility classes): if the bar does not hide, that is why, so confirm with BNDRY before relying on it. Keep `tab-style: "progress"` regardless. With the bar hidden, **every step MUST carry its own `$el: "h2"` heading as first child**; do not use `hideProgressLabels` for this.

**Grid.** Every step has `stepInnerClass: "grid grid-cols-2 gap-4"` (without it `col-span` classes do nothing). Every `$formkit` direct step child has `outerClass` of `!col-span-2`, or `!col-span-1` only for fields that belong side by side (first and last name, start and end date); no `!max-w-none` (the theme's global `outer` already sets it) and no spacing, colour, display or border classes. Every `$el` direct step child, including conditional wrappers (`if` and `key`), has `!col-span-2` in `attrs.class`. Repeaters need `outerClass: "!max-w-none !col-span-2"`, plus `contentClass: "grid grid-cols-2 gap-4"` when their children are short fields.

**No layout-only `$el: "div"` wrappers** (no `if`, no `key`, grid class or not), including one wrapping the whole form: give the children `!col-span-1` or `!col-span-2` directly, or use a proper `step`. They are no-ops in a grid and, worse, the Form Summary cannot see through any `$el: "div"` to the fields nested inside, so the summary renders blank with no error.

**Prefer steps over numbered sections.** Steps make the progress bar meaningful, let users save and resume, and surface conditional logic through `if` on the step. But steps have overhead, so very short steps feel choppy:

- **2-8 fields on one topic:** one step, no internal headings (the step `label` is the heading).
- **9-20 fields on one topic:** one step, a single `h3` at the top and at most one or two sub-headings with descriptive names ("Personal details"), never "Section 1".
- **Several topics of 2+ fields each, or more than ~20 fields:** separate steps.

When in doubt prefer the extra step. At most one `h3` per step by default.

### Field Rules

- `name` is **mandatory** on every field — it becomes the key in submitted data.
- `id` is **mandatory** on any field referenced by `$get()`.
- **`id` must always equal `name`** on the same field. They serve different purposes (`id` is for `$get()` expression scoping; `name` is the submitted data key) but must be kept in sync. If they diverge, `$get(id)` resolves correctly but the data is keyed under `name` — creating a confusing disconnect that is hard to debug.
- **Field `name` values must never match any step `name` in the same multi-step form.** FormKit's scope resolution can confuse a field node with a step node of the same name, producing wrong `$get()` results and garbled submitted data. If a step is named `incident_details`, no field anywhere in the form should also be named `incident_details` — rename the field (e.g. `incident_description`).
- Field `name` values must be unique within their step.
- Select option values are **always strings** — use `* 1` to cast when doing arithmetic.
- **`select` vs `dropdown`**: Default to `$formkit: "dropdown"` (FormKit Pro) for all picklists — short fixed lists, long lists, and searchable lists alike. Standard BNDRY attrs: `deselect: !required`, `selectionRemovable: !required`, `popover: true` (the custom-fields converter applies these automatically; hand-written schemas should set them explicitly). Use `$formkit: "select"` only for narrow special cases — primarily **scoring fields**, where option values feed arithmetic expressions (`* 1` casts, `$get(id).value` summed across fields) and the native `select` is a better fit than the Pro dropdown.
- **Keep validation co-located** with the inputs that own it — don't centralise validation rules in a separate structure.
- **Prefer `form`, `group`, and `list` composition** over manual object or array assembly in submit handlers.

**Available input types:**

Standard: `text`, `textarea`, `select`, `radio`, `checkbox`, `date`, `datetime-local`, `file`, `number`, `email`, `tel`, `url`, `hidden`

FormKit Pro (pre-registered in BNDRY): `datepicker`, `dropdown`, `repeater`, `currency`, `mask`, `autocomplete`, `slider`, `rating`, `taglist`, `toggle`, `togglebuttons`, `colorpicker`, `transferlist`, `unit`

BNDRY Custom: `signature`

**FormKit Pro inputs** are commercial FormKit add-ons. In BNDRY they are all pre-registered and available — no additional setup is needed. However, when recommending or implementing a Pro input, mention that it is a Pro input in any user-facing summary.

### Theme Compatibility

At build, edit, and audit time, schemas must be evaluated against [references/bndry-theme-reference.md](references/bndry-theme-reference.md) — the bundled reference for what the BNDRY theme handles automatically, the safe classes schemas may set, the available inputs, and the plugin behaviour you can rely on.

**Platform facts you can rely on:**
- `$formkit: "multi-step"` and `"step"` are available
- All FormKit Pro inputs are available (datepicker, dropdown, repeater, taglist, etc.)
- Textareas auto-expand — do not set fixed heights
- The `signature` custom input is available — see Signature Input Rules below
- Locale is `en-AU`

**Key facts from the theme** (verify current values against references/bndry-theme-reference.md — do not rely on this list alone):

- **Global `outer` section** — the theme applies `max-w-none` to all `$formkit` inputs by default. `!col-span-1`/`!col-span-2` in `outerClass` are safe because the theme sets no `col-span` or grid placement classes on fields.
- **`multi-step__wrapper`** — `tab-style: "progress"` activates a set of `group-data-[tab-style=progress]/wrapper:` selectors across `multi-step__tabs`, `multi-step__tab`, and `multi-step__badge` — providing step dots, connector lines, visited/active colour changes, and full dark mode support. These styles do not activate without the `tab-style` attribute.
- **`repeater__content`** — the theme applies a flex column layout by default. `contentClass: "grid grid-cols-2 gap-4"` overrides the display to grid. This is the correct and safe pattern.
- **`stepInnerClass`** — the theme defines nothing for this prop. It must always be set explicitly on every step: `"stepInnerClass": "grid grid-cols-2 gap-4"`.
- **Grid placement classes** — the theme does not set `col-span`, `gap-`, or `grid-cols-` classes on fields or steps (only inside the datepicker's internal calendar UI, which never affects step or field layout). Grid placement classes in `outerClass`/`contentClass`/`stepInnerClass` have zero conflict risk.
- **Label colour tokens** — confirm the current colour tokens in references/bndry-theme-reference.md. `$el` heading classes must use the same tokens for visual consistency.
- **Button styling** — the theme controls all button appearance (submit, multi-step prev/next, repeater add). Schemas must not add button-related class overrides.

**Safe `outerClass` values for `$formkit` fields:**

```
"outerClass": "!col-span-2"   ← full-width
"outerClass": "!col-span-1"   ← half-width pair
```

Do not add `!max-w-none` to regular field `outerClass` — the global theme outer already applies `max-w-none` to every `$formkit` input, so adding it is redundant noise. `!max-w-none` is only needed on the multi-step root and repeater nodes, where the theme constrains their width. Everywhere else it is unnecessary.

Do not add spacing, colour, display, or border classes to `outerClass` — the theme handles all of those for `$formkit` nodes.

#### Runtime utility classes must already be compiled

BNDRY's stylesheet is compiled from the platform's own source and theme — **never from form schemas**, which live in the database. A utility class generates CSS only when it appears in that compiled set.

Consequence: a utility class that appears **only** in a schema's JSON has no CSS rule generated for it, so it silently does nothing at runtime. This is why the common layout classes are safe (`!col-span-1`, `!col-span-2`, `!max-w-none`, `!block`, `!inline-flex`, the heading/​colour tokens) — they are part of the compiled theme. But reach for any *other* utility in a schema (e.g. `!hidden`, an arbitrary variant, a one-off colour) and it may be absent from the build and have zero effect — with no error.

Before using a non-standard utility in a schema, stick to the classes documented in [references/bndry-theme-reference.md](references/bndry-theme-reference.md). If a schema genuinely needs one that isn't documented there, ask BNDRY to enable it rather than assuming it works. Do **not** debug this by staring at the schema: the schema can be perfect and the class still be a no-op because the CSS was never generated.

### Australian Defaults

BNDRY is an Australian platform. All schemas must use Australian conventions unless explicitly told otherwise:

- **Phone**: Use `tel` type (not `text`). Placeholder format: `04XX XXX XXX` (mobile) or `+61 X XXXX XXXX` (landline).
- **Address**: Use "City / Suburb", "State / Territory" (as a `dropdown` with AU states: NSW, VIC, QLD, SA, WA, TAS, NT, ACT), and "Postcode" (4-digit, validation: `matches:/^\d\d\d\d$/`). Never use "Zip Code".
- **Currency amounts**: Use `$formkit: "currency"` (FormKit Pro), not `"number"` or `"text"`. Always configure with Australian locale:

  ```json
  {
    "$formkit": "currency",
    "currency": "AUD",
    "displayLocale": "en-AU",
    "decimals": 2,
    "minDecimals": 2,
    "min": 0
  }
  ```

  The form editor warns "Save with schema warnings?" (`currency` fields usually need options) for every `currency` input; that warning is a known false positive. Use `"step": 0.01` for cent-precision entry. Only add `"max"` when there is a documented business reason for the cap — do not set arbitrary maximums on financial amount fields. The `currency` prop takes an ISO 4217 code; `displayLocale` controls number formatting (thousands separators, decimal symbol).

- **Currency label** — always AUD, not USD. Never use `$`.
- **Legal terminology**: Use "criminal offence" (not "felony"), "secondary school" (not "high school"), "university" (not "college").
- **Gaming terminology**: Use **"player"** (not "gambler"), a neutral term that fits a regulated-customer context, in labels, option values, help text and placeholders. Use "gambler" only if the user asks, or when quoting legislation or regulator material verbatim.
- **Club-specific names depend on the deliverable.** A **shared library schema** (reused across tenants) never embeds a specific club, venue or brand name in labels, option values, help text, placeholders or examples; use generic equivalents ("high-tier loyalty member", "the venue", "the club"). A **tenant's own form** keeps that tenant's real names; stripping them is wrong. Ask which deliverable it is at planning, and if pasted source material contains a specific name, ask before changing it.
- **Citizenship**: Reference Australia, not the United States.
- **BNDRY style** — all prose-bearing fields (`help`, `placeholder`, `$el` heading text) follow these rules: sentence case, Australian English (`-ise`, `-our`, `-re`), no full stops inside acronyms, single space after full stops, no banned filler phrases (`please note`, `in order to`, `utilise`, `leverage`). These cover schema work; the full BNDRY style guide is `references/bndry-style-reference.md` — consult it only when unsure about a specific term, name, or convention (regulator names, legislation citation, apostrophes in compliance terminology).
  - **Label case is chosen once at planning** (field, option and step labels, headings): sentence case ("Date of birth", "Source of funds") is the default and the reference's own convention; Title Case is used only when the user asks for it. Use the same case in the custom fields.
- **Dates**: Use `$formkit: "datepicker"` (FormKit Pro) for all date-only fields — not `$formkit: "date"` (native HTML). Native date inputs have inconsistent mobile UX, no BNDRY theming, and submit ISO `YYYY-MM-DD` strings. The standard datepicker config:

  ```json
  {
    "$formkit": "datepicker",
    "clearable": true,
    "format": { "date": "long" },
    "overlay": true,
    "pickerOnly": true,
    "sequence": ["day"]
  }
  ```

  For fields requiring both a date and a time, use `$formkit: "datepicker"` with `sequence: ["day", "time"]`, `pickerOnly: true`, and `overlay: true`. The time format must be `"short"` — `"2-digit"` is not a valid value and causes the field to be completely non-interactive (no typing, no picker opens). Do not set `pickerOnly: false` — typing dates is error-prone and the picker is the preferred UX.

  **Do not use hardcoded `maxDate` or `minDate` as age gates** (e.g. `"maxDate": "2002-12-31"` to enforce 18+). These values become stale as time passes — a date that was under-18 last year is over-18 this year, and the field will reject it. If the form genuinely needs a fixed calendar boundary (e.g. "incident must have occurred before 2025-01-01"), `maxDate`/`minDate` are appropriate. For age-based restrictions, validation belongs in application logic, not the schema.

### File Input Rules

All `$formkit: "file"` inputs are automatically enhanced by BNDRY's file handling. Understanding what it does automatically prevents double-handling and misuse.

**What the plugin does automatically:**
- Adds `fileExt` validation — rejects files with unsupported extensions or double extensions (e.g. `file.backup.pdf`)
- Adds `fileSize` validation — rejects files over the configured limit (default: 10,240 KB, about 10 MB)
- Renders a file viewer below the input showing uploaded files with preview/download
- Skips re-validation on already-uploaded files (those with a `.resource` property from a prior save)

**Supported extensions** — the plugin's `fileExt` validation only permits these types. Any extension outside this list will be rejected on validation, regardless of what `accept` shows in the picker:

```
doc, docx, ppt, pptx, xls, xlsx, csv, txt, odt, ods, odp, pdf, jpg, jpeg, png, json
```

Video formats (`.mp4`, `.mov`, `.avi`, `.mkv`), email formats (`.msg`, `.eml`), GIF (`.gif`), and all other formats are **not supported** and must not appear in `accept`.

**Default accepted extensions** (when no `accept` is specified): all of the above.

**Key props to set explicitly:**

- **`accept`** — comma-separated extension list (e.g. `".pdf,.png,.jpg,.jpeg"`). `accept` is only a picker hint: it does not restrict what can be dropped on the field, and the plugin's `fileExt` validation enforces the actual restriction. Keep it a subset of the supported extensions above.
- **`multiple: true`** — allows multiple files in one field. **Default to `multiple: true` for all file fields** unless the field is explicitly single-file (e.g. a single ID document, single profile photo). Most real-world document uploads benefit from accepting multiples, so the burden is on justifying a single-file field, not on enabling multiple.
- **`validation: "required"`** — works as expected; field is invalid until at least one file is attached or already uploaded.

**Do not** add `fileExt`, `fileSize`, or `fileUpload` to the `validation` string — the plugin applies these automatically. Adding them manually causes double-validation errors.

---

### Signature Input Rules

BNDRY includes a custom `$formkit: "signature"` input. It provides canvas-based signature capture, uploads the drawn signature as a JPEG to BNDRY's file storage, and displays existing uploaded signatures with a re-sign flow.

**Available props:**
- `penColor` — ink colour (default: `'navy'`). Leave unset to use the BNDRY default.
- `backgroundColor` — canvas background colour. Leave unset to use the theme default.
- `strokeWidth` — line width for the signature stroke. Leave unset to use the default.

**Rules:**
- Use `outerClass: "!col-span-2"` like all other direct step children.
- `validation: "required"` works and marks the field invalid until a signature is drawn and saved.
- The stored value is a **file reference** to the Files service — not a base64 data URL or string. Treat it like a file field value.
- Do **not** place a `signature` input inside a `repeater` — canvas-based inputs do not scale correctly within repeater rows.
- Do **not** override `penColor` or `backgroundColor` with arbitrary colours — the BNDRY defaults are intentional and consistent with brand guidelines.

**Minimal signature field:**
```json
{
  "$formkit": "signature",
  "name": "signed_by",
  "label": "Signature",
  "validation": "required",
  "outerClass": "!col-span-2"
}
```

---

### Expression Rules

FormKit uses a limited expression parser — **not JavaScript**.

The only safe way to reference a field's live value is `$get(field_id).value`.

**Valid operators:** `+`, `-`, `*`, `/`, `%`, `&&`, `||`, `===`, `!==`, `==`, `!=`, `>=`, `<=`, `>`, `<`

**`children` expression strings must start with `$:`** — FormKit only evaluates `children` strings as expressions when they begin with `$:`. The `if` property always evaluates expressions regardless of prefix. If a `children` string starts with `(` or any other character, it renders as literal text.

**Arithmetic on select values** — always cast with `* 1`:

```
$get(score).value * 1 + $get(other).value * 1
```

**Preventing NaN on unselected fields** — when a select has no value yet, `$get(id).value` returns `undefined` and `undefined * 1 = NaN`. Do **not** use `|| 0` fallbacks in `children` expressions (this adds a `(` prefix which breaks expression parsing). Instead, set a default `value: "0"` on the select's first option and on the select itself so the value is never undefined.

**Forbidden patterns:**

- **No method chaining after `.value`** — `.includes()`, `.length`, `.trim()` etc. will **hard-crash the app**.
- **No `$field_name` references** — this looks at the schema data scope which BNDRY doesn't populate. It silently resolves to `undefined` and logic will never trigger. Always use `$get(field_id).value`.
- **No `|| 0` fallbacks in `children` expressions** — wrapping with `($get(x).value || 0)` causes the string to start with `(` instead of `$:`, so FormKit renders it as literal text instead of evaluating the expression.

### Conditional Fields

- The **trigger field must have an `id`** and the **conditional node must have a `key`** (otherwise Vue reuses DOM nodes and you get ghost values). Use `===`. For OR, repeat `$get()` on each side.
- **Sibling conditional `$el: "div"` sections** need more than a `key` on the wrapper: every `$formkit` field inside each section also needs a `key` (use its `name`), or Vue reuses DOM nodes positionally across sections and a text field inherits the rendering of a radio.
- **Conditional steps.** `if` (and `key`, `name`, `label`, `stepInnerClass`) on the `$formkit: "step"` node hides the whole step and removes it from the progress bar. Use it whenever a whole topic depends on an answer; never wrap every field of a step in conditional divs (that leaves a stub step). Example: `"if": "$get(pep_tier).value === 'tier_4'"`.
- **Checkbox groups cannot be triggers.** A group returns an array, so `=== 'value'` never matches and `.includes()` crashes the app. Use a `radio` for a Yes/No gate.
- **"Select all that apply" where each option gates its own section:** one bare single `checkbox` per option (no `options`, own `name`/`id`, `!col-span-1`) under a shared `h3`, each gating with `=== true`. It reads as a multi-select, and each box is independently filterable and mappable. This is the canonical BNDRY pattern.

```json
{ "$formkit": "checkbox", "name": "regulated_by_austrac", "id": "regulated_by_austrac", "label": "AUSTRAC", "outerClass": "!col-span-1" }
```
```json
{ "$formkit": "step", "if": "$get(regulated_by_austrac).value === true", "key": "austrac_step", "name": "austrac_details", "label": "AUSTRAC", "stepInnerClass": "grid grid-cols-2 gap-4", "children": [ ... ] }
```

- **Multi-select with "Other".** Do not add a sibling `checkbox`/`radio` gating an "Other (specify)" field (it takes a full grid row and leaves a gap). Fold "Other" into the group's `options`, or always render the specify field. (Use the per-option checkbox pattern above when each option gates a section.)
- **Single checkbox** (no `options`) returns boolean: `=== true`, never `=== 'true'` or an option value. `radio` and `select` values are always strings.
- **`$get()` inside repeater children** resolves at form scope, not the row, so intra-row conditionals are not possible in a schema; handle them in the app.
- **`required` cannot be conditional** (`validation` is static; there is no `requiredIf`). Either put the field inside a conditional wrapper or step that only renders under that answer and mark it `required` there, or make it plainly optional. Corollary: never make `required` an identifier only some entity or answer types have (an ACN on a form that allows sole traders silently blocks them from submitting).

### Entity mapping

A form answer can be written onto the entity's fields through the manual Sync to entity step. Put `"meta": {"entityField": "<path>"}` on the input node (never a top-level key). Custom field paths are `customFieldValues.<group_key>.<field_key>`; native paths are listed by the app's field catalog. The full contract (type matrix, option alignment, recipes, freshness, revisions, limits, verification) is [references/form-field-mapping.md](references/form-field-mapping.md); the rules that bite forms are:

- **Design both files together** and write the field map first. Custom field schema first, then forms.
- **Sync reads the saved answers and sorts each into Fill, Unchanged, Overwrite (the user picks Keep current or Use new) or No answer (kept unless the user picks Clear).** A blank or hidden answer therefore never clears an old value on its own, but the preview lists it, so no always-visible or default-false design is needed. A Yes/No gate is a `radio` mapped to a custom `radio`; for a dependent date or note behind a gate, map the gate too and say in the label that the value is only current when the gate is `yes`.
- **Yes/No never maps to a bare checkbox** (`no` writes `true`). A multi-select maps to a checkbox-with-options field, never a single value. Free text and numeric option values never map to a date. Decimals need a `NUMBER_TYPE_FLOAT` field.
- **Option values equal** the custom field's option values, lowercase.
- Give each mapped group a required **last completed** date, and add the **sync reminder callout** (snippet below); a callout cannot detect or enforce the sync.
- Field and step `name`s become part of an API once the form has responses: do not rename them casually.
- Run `scripts/check_form_field_mapping.py`. The app's own mapping check does not flag an unknown destination, a multi-select mapped to a single value or a decimal mapped to an integer field.

### Computed Display Fields

- **NEVER** use a `$formkit` input with a `value` expression for calculated fields — this creates an infinite re-render loop that bricks the app.
- Use `$el` divs instead — they render the expression result without feeding it back into form state.
- For banded ratings (Low / Medium / High), use nested `if/then/else` objects in the `children` property of an `$el` div.
- The full sum expression must be **repeated in every `if` condition** — there is no way to store intermediate values in FormKit schema.

### Backend errors and Vue state

Normalise backend validation errors into FormKit addresses: form-level errors to `node.setErrors(...)`, field-level errors to dot-notation addresses (`group.list.2.name`). In Vue components do not mirror FormKit state into refs or watchers; read `node.value` or `$get(id).value`, and model cross-field behaviour in the FormKit tree before adding event plumbing.

### Styling Conventions

The centralised FormKit theme (documented in [references/bndry-theme-reference.md](references/bndry-theme-reference.md)) styles every `$formkit` node; schemas must not override it.

- **No inline `style` attributes**, no custom colours, backgrounds or borders on `$formkit` nodes, and nothing that assumes light or dark mode (the theme handles `dark:` variants). Flag a needed visual to the user instead of styling it in a schema.
- **`$el` nodes are raw HTML** and the theme cannot reach them. Section headings (`h2`, `h3`) therefore carry classes via `attrs.class`: both use `!block`, `!col-span-2`, `mb-1.5` and `formkit-label`, and the colour tokens must match the theme's label tokens (confirm them in references/bndry-theme-reference.md; `h3` after another heading adds `mt-2`). Styling headings through `attrs.class` is the supported pattern; it is not an override of the theme, which cannot reach raw `$el` HTML.

```json
{ "$el": "h2", "attrs": { "class": "<label-colour-tokens> font-bold <label-dark-tokens> !block mb-1.5 formkit-label !col-span-2" }, "children": "Step title" }
```

- Do not wrap headings in a parent `div`; use the heading as a direct step child.
- **Spacing.** `$el` nodes get no automatic spacing: intro text divs (`div` containing `p`) use `mb-4 !col-span-2`; computed display blocks use a parent `div` with `mt-4 mb-6 !col-span-2` (value `text-2xl font-semibold`, helper text `text-sm opacity-70`).
- **Real elements work.** Long reference content is a `ul` (`list-disc pl-5`) of `li`, not a comma run-on. Reference content that should not dominate the step is a native `details` with a `summary` child (no JS, collapsed by default, `"open": true` to start open); use only compiled utilities (`cursor-pointer`, `select-none`, `list-disc`, `pl-5`, `opacity-70`).

```json
{ "$el": "details", "attrs": { "class": "mb-4 !col-span-2" }, "children": [
  { "$el": "summary", "attrs": { "class": "cursor-pointer select-none text-sm font-medium" }, "children": "Which countries are sanctioned?" },
  { "$el": "ul", "attrs": { "class": "list-disc pl-5 mt-2 text-sm opacity-70 space-y-1" }, "children": [ { "$el": "li", "children": "Country A" } ] }
] }
```

### Validation Messages for Long Labels

The default `required` message echoes the label ("<label> is required."), which reads badly when the label is a question or a long sentence. For every **required** field with such a label add `validationMessages: { "required": "This question is required" }` (per input; there is no form-level inheritance). Leave short noun labels on the default. For a batch rollout, edit the JSON with a script that targets fields by `name`.

### Regex in `matches` Validation

FormKit's string-style validation parser has two characters that **cannot appear inside `matches` regex patterns** because the parser consumes them before the regex engine ever sees them:

1. **Curly braces `{` `}`** — the expression parser treats these as its own syntax, so quantifiers like `\d{4}` or `[0-9 ]{9,12}` silently break. The regex never matches and the field becomes impossible to fill in.

2. **Pipe `|`** — the validation parser splits on `|` to separate rules (e.g. `required|matches:...`). A pipe inside a regex (e.g. `(\+?61|0)` for alternation) is split at the `|`, producing two broken partial rules. The field rejects all input.

**Rules:**
- **Never use curly-brace quantifiers** (`{n}`, `{n,m}`) — repeat the character class or `\d` explicitly instead.
- **Never use pipe `|` for alternation** — restructure the pattern to avoid it (use character classes `[ab]`, optional segments `a?b?`, or `*`/`+` quantifiers).

| Instead of | Write |
|---|---|
| `\d{4}` | `\d\d\d\d` |
| `\d{3}` | `\d\d\d` |
| `[0-9 ]{9,12}` | Spell out the grouping structure, e.g. `\d\d\d ?\d\d\d ?\d\d\d` |
| `(\+?61\|0)` | `\+?\d` or spell out as optional segments |
| `(yes\|no)` | Use a character class or restructure the logic |

For variable-length patterns (e.g. phone numbers), use `*` or `+` quantifiers instead — these are single characters and are not affected.

### Information callouts

For a highlighted notice (a sync reminder, a warning), use a `div` with the app's `alert alert-warning` classes, never amber or other colour utilities: the theme remaps the amber scale and most of it is not compiled. Put the text inside nested `$el` nodes, because a bare string in a `children` array is rejected by the editor lint (`Each FormKit schema node should be a JSON object`), and give the `div` `!col-span-2` like any step child:

```json
{
  "$el": "div",
  "attrs": { "class": "alert alert-warning mt-4 mb-4 !col-span-2" },
  "children": [{ "$el": "span", "children": [
    { "$el": "strong", "children": "Sync this form to the record. " },
    { "$el": "span", "children": "Before you finish, open Form actions, choose Sync to entity and select Update entity." }
  ] }]
}
```

This exact snippet renders as one `div.alert.alert-warning` containing the span, strong and span (checked by mounting it in FormKit under jsdom); the app's editor lint reports nothing for it. `templates/snippets/sync-reminder-callout.json` has the full wording.

### Design notes

- **Multi-select.** A dropdown with `multiple` is fine for capture but cannot gate a section (the value is an array) and cannot map to a single value. For options that each open a section use one bare checkbox per option.
- **Outcome versus next steps.** Keep the process outcome (a dropdown) separate from the follow-up actions (a tick-list); one list for both mixes "what was decided" with "what happens next".
- **Always-needed questions stay outside conditional steps.** Anything that must be answered does not belong inside an `if` step or wrapper.
- **Reuse option lists** across sibling forms: define the list once in the field map and emit it everywhere, so values cannot drift.
- **Names are an API.** Once a form has responses, renaming a field or step `name` orphans saved data and any mapping, report or rule that reads it.

### Snippets

`templates/snippets/` holds one file per reusable pattern. Each has `formNodes` (paste into a step), `customFieldGroup` (the matching custom field JSON, ready for the custom field schema) and `notes`; the mapping line, default and option values already agree. They are tested with both validators by `scripts/test_snippets.py`.

| File | Pattern |
|---|---|
| `yes-no-gate.json` | Yes/No radio with default, gating a date and notes |
| `next-steps-tick-list.json` | One bare checkbox per next step, with an "Other" tick and detail |
| `outcome-dropdown-with-other.json` | Outcome dropdown mapped to a custom select, with an "Other" detail |
| `date-range.json` | Two dates side by side |
| `completed-by-pair.json` | Completed by and last completed date |
| `sync-reminder-callout.json` | The sync reminder callout (no mapping) |

### Known Failure Modes

Symptom first, worst to least bad. The rule behind each is in the checklist and the reference above.

| Symptom | Cause and fix |
|---|---|
| Form save fails before the request leaves the browser (`cannot decode message google.protobuf.ListValue from JSON object`) | Root is an object; wrap it in `[ ... ]` |
| "Each FormKit schema node should be a JSON object" | A bare string in a `children` array; nest the text in an `$el` span |
| App freezes (infinite loop) | `$formkit` input with a computed `value`; use `$el` divs |
| App crashes with no error | Method chaining after `.value`; use equality checks |
| Regex validation never matches / rejects all input | `{n}` quantifier or `\|` alternation in `matches`; spell the pattern out |
| Conditionals never fire | `$field_name` used instead of `$get(id).value`; trigger has no `id`; single checkbox compared with `'true'` instead of `=== true`; a checkbox group used as the trigger |
| Fields show wrong data or wrong input type across conditional sections | Conditional node or its `$formkit` children missing `key` |
| Arithmetic returns NaN | Select values not cast with `* 1`, or a scoring select with no default `value: "0"` |
| Expression renders as literal text | `children` string does not start with `$:` (for example a `\|\| 0` wrapper) |
| Gap below a checkbox group; stub step in the progress bar | A sibling checkbox gating "Other"; whole step wrapped in conditional divs (put `if` and `key` on the step) |
| `$get()` in a repeater row returns the wrong value | `$get()` resolves at form scope; no intra-row conditionals |
| Currency shows as a raw number; date input looks native; date+time picker is non-interactive | Use `currency` with AUD config; `datepicker` with standard config; `format.time: "short"` |
| Datepicker rejects valid dates | Hardcoded `maxDate`/`minDate` used as an age gate |
| File double-validation errors / file rejected despite being in `accept` | `fileExt`/`fileSize`/`fileUpload` in `validation`; `accept` lists an extension outside the supported 16 |
| Fields lose grid placement or span the wrong width | Step missing `stepInnerClass`; direct child missing `!col-span-1`/`!col-span-2` |
| Review/"Form Summary" step is blank | Fields nested in an `$el: "div"` (layout-only or conditional) are invisible to it; remove the wrapper |
| `$el` elements run together, concatenate or are unstyled | Add `mb-4`, `mt-2`, `!block` and the standard heading classes |
| Schema class does nothing | Utility never compiled into BNDRY's stylesheet; use a class from the safe set in references/bndry-theme-reference.md |
| Saved form data lost on reload | Multi-step root has no stable `name` |
| Field name collides with a step name | Rename the field |
| Repeater `validation` ignored; signature canvas broken in a repeater | Use `min: 1`; signature must be a direct step child |
| Validation error echoes the whole question | Add `validationMessages: { "required": "This question is required" }` |
| An entity type can't submit | `required` on an identifier only some types have; gate it or make it optional |
| Sync reports "skipped" for a mapped answer | Option values differ from the custom field's, or the types are incompatible (type matrix) |
| Sync fails with `unexpected additional properties` | The entity is pinned to an older custom field schema revision; use the entity's Migrate button |
| Sync writes `true` for a "No" answer | A Yes/No radio mapped to a bare checkbox; map it to a custom `radio` |
| A later review leaves an earlier answer on the entity | A blank or hidden answer is kept unless the user clears it in the Sync preview, where it shows under No answer; add a last-completed date so the value's age is visible |
| "Save with schema warnings?" on a form with a `currency` input | Known false positive (fields "usually need options") |
