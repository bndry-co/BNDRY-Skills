---
name: cel-risk-rating
description: Use when building, editing, or auditing CEL risk rating rule expressions for BNDRY, the Rule.expression strings that feed a tenant's risk scoring engine (Settings, Risk Rating page). Covers the EntityEvaluationInput field surface (this.entity.*, this.activityLogs.*), the must-return-int constraint, custom field double-casting, oneof and payload guard patterns, the additive-sum aggregation model, risk rating level threshold ordering, and known silent-failure modes, plus a base library of entity-attribute and time-window rules to copy. Trigger phrases "CEL risk rule", "risk rating expression", "write a CEL rule", "risk rating rule for BNDRY", "audit our risk rules", "why is this entity rated wrong". Not for the FormKit expression language used in form schemas (see bndry-formkit-schema), which is a different engine with different syntax and failure modes.
argument-hint: "[rule description or file] [--audit]"
---

# BNDRY CEL risk rating

This skill is specific to BNDRY. A bad FormKit expression crashes the app loudly. A bad CEL risk rule does the opposite: it compiles, it saves, it runs, and it silently mis-rates entities forever. BNDRY's evaluation swallows per-rule errors by design, and the save gate only proves that each expression compiles to an integer; nothing runs a rule at save. This skill is the gate for what compiling cannot catch: runtime errors, silent zero values and rules that match the wrong entities. Follow every rule below.

Before writing an expression, know the language: [references/cel-docs-index.md](references/cel-docs-index.md) (the CEL specification, cel-go documentation, core properties). Before writing a rule from scratch, look in [references/rule-library.md](references/rule-library.md): 18 entity-attribute rules and 14 time-window rules, each checked on synthetic entities, ready to copy and adapt. BNDRY's CEL environment is a fairly stock cel-go setup, with no exotic syntax beyond two BNDRY functions (`now()`, `toTimestamp()`).

---

## 0. Verify tenant reality first

Never assume a tenant has what a generic BNDRY setup would have. Tenants exist with zero custom fields, and a tenant-defined activity type *label* is never the value stored anywhere a rule can read (only the resource name is).

Before drafting a single expression, verify each of the following against the **actual** tenant, not a generic mental model and not what a similar tenant has:

- **Risk rating level thresholds and labels.** Check the tenant's Settings, Risk Rating Levels page directly. Never assume `0/25/50/75/100` and `LOW/MEDIUM/HIGH/CRITICAL`: a tenant's labels and thresholds can be, and often are, entirely custom.
- **Activity log types.** List the tenant's activity types (`GET /v1alpha/activityLogTypes?filter=<label>`, a fuzzy match on the label) to check that a tenant-specific type the rule needs exists, and to get its exact `name` (for example `activityLogTypes/example-event`). **The label shown in the UI is never the value stored in `activityLogType`.** Only the resource `name` is. The name is a slug of the label unless the creator passed an explicit id through the API (the UI never does), so a slug is a first guess to confirm, not a fact. An activity type is a bare label with no other fields (no amount, no category, no severity), so even a confirmed match only proves "this kind of event was logged", never a dollar figure or magnitude.
- **Custom field schema, only when a rule reads `entity.customFieldValues`.** Plenty of tenants have no custom fields at all. When a rule does read one, ask for the Settings custom field JSON (the one with `fieldDefinitions`): it shows each field's kind and its option values. The UI's CEL schema tree shows types only (every select and text field reads `string`), so it cannot tell you which values a field can hold or whether a key exists. Custom field values reach an entity only through a manual form sync ("Form actions", then "Sync to entity") or an API write, so design a rule that reads one together with the form that fills it; see `references/form-field-mapping.md` in the `bndry-custom-fields-schema` skill (the same file ships in `bndry-formkit-schema`). Until someone syncs, the field is absent on the entity.
- **Risk rating label casing, if a rule compares against `riskDetails.riskRating`.** The comparison is case-sensitive against whatever the tenant typed into Settings, Risk Rating Levels. Read the exact string; don't guess a casing convention.

If any of these don't already have what the rule needs (no matching activity type, no custom field, thresholds different from assumed), **that's a finding to report back**, not something to paper over with a guessed value. A fabricated resource name compiles fine and fails **silently** at runtime (a missing-key error, caught per rule as described in 3.C). That is exactly the failure mode this skill exists to prevent, and a much worse outcome than saying "this tenant doesn't have that yet."

---

## 0b. Mapping a written methodology to real signals

This applies whenever the task is converting a customer's own written risk rating methodology into rules. Confirming a signal *exists* (section 0) is necessary but not sufficient. You also have to confirm what actually **causes** it to exist, and whether it's shared across more than one tier of the methodology.

- **A label that sounds like a threshold is not proof of a threshold.** A tenant-defined activity type, tag or comment field can only ever prove "an event of this general kind was logged", never a specific dollar amount, count or other magnitude, because none of these free-form signals carry a structured numeric field. A name like "High-value event" doesn't mean every instance crossed whatever dollar threshold the methodology names. Ask directly what triggers staff to apply it; don't infer a gating rule from a plausible-sounding name.
- **Don't chain inferences about *why* a signal exists.** "This label is applied, so the customer must have done X to earn it" is a guess about their operational process, not a fact, and it's easy to get backwards. Ask, don't infer.
- **When a methodology lists near-identical required actions for two different tiers, expect one shared workflow serving both.** Compliance documents often reuse the same list of required actions across adjacent risk tiers. That is a strong hint the customer has one operational workflow (one form, one workspace type) that fires for either trigger, not two independently trackable ones. If the available signal can't tell the tiers apart on its own, that's the open question to raise, not something to resolve by picking an arbitrary priority order between the rules.
- **Platform-generated signals beat manually applied ones.** An activity log that fires automatically from a real user action (opening a workspace from a specific form template, filing a suspicious matter report, a screening result coming back) is structurally guaranteed to correspond to something happening. A freely chosen tag or comment is only as reliable as staff discipline. Prefer the former whenever both exist for the same condition.
- **A customer's own named process is not a BNDRY platform concept, even when it sounds like one.** A workspace called "Onboarding review" is a tenant-specific form template, unrelated to BNDRY's generic identity verification machinery of a similar-sounding name. Don't assume a customer's terminology maps onto an existing platform feature because the words overlap.
- **For every condition in a written methodology, find and cite a specific, verified signal, or report the gap.** Don't approximate a missing signal with the nearest-sounding proxy; that is the silent wrong-result substitution this skill exists to catch. "Nothing in BNDRY tracks this today" is a valid, useful finding.
- **Check where an attribute already lives before proposing a custom field for it.** In order: a standard entity field, an annotation (`this.entity.annotations`), an external id (`this.entity.externalIds`), a tag, an activity log, and only then a custom field. A customer tier, for example, may already be an annotation.
- **A rule that reads a field the tenant doesn't have can be "fixed" two ways, and they differ.** Literal: keep the branch and hand over the field definition it needs (key and option values spelt exactly as the rule expects); the branch stays inert until the field exists. Intent: re-point the branch at a signal the tenant already records, which changes outcomes for real customers. Show both with the outcome difference and let the customer choose.

---

## 0c. Methodology shapes beyond a simple points system

A methodology is rarely a clean additive points score with a Low floor and crisp, individually sufficient triggers. Policies differ from that in these ways:

- **The default may not be the floor.** Some policies give every new customer a **Medium** rating by default, with **Low** reachable only by explicit downgrade evidence. Read the customer's own stated default rating before assuming a rule total of `0` should land on the lowest band. It may need to land in the middle, which changes how every rule's magnitude and every threshold should be sized.
- **Not every methodology wants full automation, and some say so explicitly.** A methodology that says it uses no numerical scoring model, and leaves its upper tiers to a compliance officer's collective judgment, is telling you not to invent a points system, because that puts weights in the customer's mouth they never gave. Scope CEL rules to the crisp, individually sufficient triggers the document lists (a specific dollar threshold, a specific screening hit, a filed report) and leave compound judgment tiers to the human reviewer. "This tier requires officer judgment per the customer's own policy, not automated" is a correct, complete answer in build mode.
- **Decide the missing-data policy with the customer, rule by rule.** A missing or unmatched value scores 0, which ranks an unknown alongside the safest entity. Ask what an unknown should score, and give "value not recorded" its own rule (library rules E1b and E6) instead of folding it into a banding rule, so the customer can see and tune it.
- **A lookup-table pattern is different from an event pattern.** Matching a free-text attribute (most commonly `individual.occupation`) against a named list of risk categories is a distinct CEL shape from "did an activity happen". See [references/example-expressions.md](references/example-expressions.md). Don't force one into the idiom of the other.
- **Entity-level risk and portfolio-level risk are different scopes, and a document often mixes both.** A rule's expression only ever sees one entity's `EntityEvaluationInput`. It has no visibility into organisation-wide statistics (regional indexes, portfolio mix, growth trends). A methodology that computes an "overall rating" from macro attributes describes a different product surface, not a per-customer rule. Flag it as out of scope rather than trying to encode it.
- **A vendor or product name in the customer's own document is not proof of which BNDRY integration is configured.** A policy might name their screening platform. That is the customer's own vendor relationship, and confirming whether and how it maps to BNDRY's screening integrations is its own section 0 verification step.
- **A weighted composite score with severity overrides is one expression, not a rule per factor.** Factors times weights, then a banded score, then highest-wins floors (a screening hit or a top severity score forces the top band, a mid severity forces at least a mid band) is a single calculation. Splitting it into a rule per factor, a normaliser and a rule per floor forces a negative-adjustment rule and a copy of every guard in every rule. The single-rule shape is in [references/example-expressions.md](references/example-expressions.md).

---

## 1. Parse arguments and determine mode

- **Description only, no file or rule pasted**: **build mode**. Write a new `Rule.expression` from the description.
- **Existing rule text, file, or tenant `RiskRating` JSON pasted**: **edit mode**.
- **`--audit`** (with rules or JSON to review): **audit mode**. Walk existing rules against the checklist below and report violations by severity.

---

## 2. Planning phase (all modes)

Before writing or changing an expression:

- **If converting a customer's own written methodology, check it against section 0c first.** Confirm the actual default rating, whether the methodology wants full automation or leans on holistic judgment for some tiers, and whether any of it is portfolio-level rather than entity-level. These change the whole shape of what you're about to build.
- **Confirm which entity subtype(s) the rule applies to.** `this.entity` is a `oneof` of `individual`, `company` and `trust`. If the rule is meant for one subtype only, it must open with `has(this.entity.<subtype>)`: reading a field on the wrong branch returns a silent zero value, never an error (see 3.B).
- **Size the rule's magnitude against the tenant's actual rating level thresholds** verified in section 0. A rule that returns `20` means nothing without knowing the real bands.
- **Confirm whether the rule needs `activityLogs`** (screening hits, prior risk rating results, reported activity) or only static `entity` attributes. Any `activityLogs[i].payload.*` access needs the oneof-branch guard from 3.B. Plan for it up front; it's easy to forget when drafting the happy path first.
- If editing an existing rule, read it in full before changing anything. A rule's `description` carries the compliance rationale; preserve or update it, don't patch the expression and leave a stale description.

---

## 3. Build and edit phase

Reference for every valid field path: [references/entity-evaluation-input-fields.md](references/entity-evaluation-input-fields.md). Ready-made rules: [references/rule-library.md](references/rule-library.md). Don't guess a path. That file is a point-in-time transcription of the schema, so check an unusual path against the schema tree in the Test Expression panel. Vetted patterns to copy, each tied to a specific rule below: [references/example-expressions.md](references/example-expressions.md). For a new rule set from scratch, start from [templates/risk-rating-skeleton.json](templates/risk-rating-skeleton.json).

### A. Compiles and type-checks correctly

- [ ] The expression's overall result is an integer, not `double`, `bool` or `string`. `Rule.expression` **must** compile to an integer; anything else is rejected. A `double` result fails with the generic message "expression does not return number" even though it plainly returns a number. That phrasing is a red flag for "you forgot to cast", not "you returned the wrong kind of thing entirely."
- [ ] Custom field numbers are CEL `double` at runtime (they are stored as JSON numbers), never `int`. Arithmetic on one uses **double literals** (`+ 5.0`, `/ 50000.0`): an int literal compiles and then throws at runtime on any entity that has the field (`int(x / 50000)` fails, `int(x / 50000.0)` works). Wrap the final result in `int(...)` as well, because the rule must return `int`; forgetting that cast is the most common way to hit the error above. Saving a rule only compiles it, so an int-literal rule saves cleanly and then fails on every evaluation. Test Expression against an entity that has the field is how you see it.
- [ ] A rule's integer result is stored as a 32-bit integer with no bounds check. A duration expressed in milliseconds overflows past roughly 24.8 days and wraps to an arbitrary, possibly negative number that is reported as `success: true`. Compare durations directly (`<= duration('720h')`) or use `.getHours()`; never carry a raw sub-day count into the arithmetic.

### B. Silent wrong-result traps

These produce no error and no log entry. They only surface as entities that are rated wrong in a way that looks plausible.

- [ ] **Every `this.activityLogs[i].payload.<branch>` access is preceded by a presence or type guard**: `has(this.activityLogs[i].payload.<branch>)`, or check `.type` first. Accessing an unset oneof branch does **not** error; it silently returns that branch message's zero value. `this.activityLogs[1].payload.rapidIdPepSanctionsResult.result.matchStatus` evaluates cleanly to `0` (`MATCH_STATUS_UNSPECIFIED`) even when that log entry is really a `custom` or `unusualActivityReport` record. Ungated, this reads as "no match" when the true answer is "wrong record type, never checked": a false negative on exactly the kind of rule (PEP, sanctions) where a false negative is the worst possible failure.
- [ ] **Entity subtype access is guarded the same way**: `has(this.entity.individual)` and so on before reading subtype-specific fields, for the identical reason.
- [ ] **Enums are compared as integers.** `this.entity.riskDetails.riskStatus == 'ACTIVE'` is a compile error, but `string(this.entity.riskDetails.riskStatus) == 'ACTIVE'` compiles and is silently always false. Use the number (`== 1`) and take the table from [rule-library.md](references/rule-library.md) section 0.
- [ ] **Custom field values can be `null`** (the API accepts it for a non-required field). Comparing one, `string()`, `int()`, `in` and `toTimestamp()` all throw on `null`; a boolean `== true` is the one safe case. Guard with `'key' in group && group['key'] != null` before using the value.
- [ ] Prefer `exists()`, `filter()` and `all()` over a hardcoded `activityLogs[N]` literal index when scanning a variable-length list. A literal out-of-range index throws a runtime error. That is *recoverable* (see 3.C), but still worse than a macro that just evaluates to `false` or empty on a short list.
- [ ] A missing key on `customFieldValues['group']['key']`-style map access also throws at runtime, in the same recoverable-but-not-clean category. If the key might legitimately not exist for some entities, guard it, or accept that the recorded failure (3.C) is intentional.
- [ ] Guard any `.toTimestamp()` call on a `Date` field with `has()` first. It converts a date string, a `Date` field that has a value, or a nested custom field object with numeric `year`, `month` and `day`. An unset `Date` field, a `Date` read off the wrong `oneof` branch and a CEL map literal all throw `toTimestamp() called on unsupported type: …`, and the message never says the value was missing. Details in [entity-evaluation-input-fields.md](references/entity-evaluation-input-fields.md).
- [ ] When a rule's guard duplicates another rule's condition (the mutually exclusive tiers pattern), the copy must be exact, not a shorter version that captures "the same idea". A partial duplicate is worse than none: it can make an entity fail every rule in the set and land on the tenant's zero-total row instead of degrading to the correct lower tier. See the worked failure in [example-expressions.md](references/example-expressions.md#the-guard-duplication-trap--an-exact-copy-not-the-same-idea-with-fewer-clauses).

### C. What "recoverable" actually means

A single bad or erroring rule does **not** fail evaluation for the whole entity. The evaluation catches each rule's error individually, records a result of `success: false` with an error message for that rule, adds `0` to the running total, and moves on. The entity still gets rated using every *other* enabled rule. This is good for resilience and bad for visibility: a broken rule is invisible in the UI unless someone opens the entity's `RISK_RATING`-type activity log and reads the per-rule breakdown. In audit mode, checking for `success: false` entries in recent activity logs is how you find rules that have been silently dead for months.

That resilience only holds when rules are independent. In a coupled set (per-factor terms plus a normaliser, say), one rule failing while the others succeed leaves the surviving terms without the term meant to cancel them, so the total drifts, typically upwards and past the top threshold (which rates as the top level; see 3.E). A single rule computing the final value fails as a whole instead (total 0, the lowest level).

### D. Rule-authoring conventions

- [ ] `title` non-empty.
- [ ] `description` explains the *compliance rationale* (why this condition matters, what regulatory or policy concern it encodes), not a restatement of the CEL syntax, which is right there in `expression`.
- [ ] `enabled` set deliberately. A disabled rule silently contributes `0`. That is useful for staging a rule ahead of go-live, but confirm it's the actual intent rather than an oversight.
- [ ] Don't design a rule assuming array position relative to other rules. Rules are evaluated concurrently and the results are summed, so the order in the `rules` array has **no** effect on the computed total or which rules fire. If two conditions genuinely need sequencing or mutual exclusion, encode that inside one expression.
- [ ] `description` agrees with the arithmetic. "Adds 0 points" over an expression that returns a count is a defect; readers trust the description.
- [ ] A categorical rule set (one that computes the final band directly) is closed. A new condition goes inside that expression as another branch; added as a separate `+N` rule it adds to the band value already computed and moves entities into a higher band than the methodology gives them.

### E. Only if also touching risk rating level thresholds

- [ ] The `levels` array stays in **ascending threshold order**. The server enforces this when levels are written, but evaluation does **not** re-validate order when it reads them. Thresholds are **inclusive ceilings**: evaluation walks the array in stored order and takes the **first** level whose threshold is `>=` the total, then stops. An out-of-order array silently produces the wrong label with no error surfaced anywhere.
- [ ] A total **above the last threshold rates as the last level** on current BNDRY releases. Older builds matched no level and wrote an empty label, so check the target environment before relying on the fallback. If unsure, keep the largest total the rule set can produce at or below the top threshold. Treat a rule set that can out-score the bands as a defect to report, because it usually means the rules and the bands disagree.

  Worked example, levels `25 LOW`, `50 MEDIUM`, `75 HIGH`, `100 CRITICAL`:

  | Total | Rating |
  |---|---|
  | negative, 0, 25 | LOW |
  | 26, 50 | MEDIUM |
  | 51, 75 | HIGH |
  | 76, 100 | CRITICAL |
  | 101 or more | CRITICAL (the fallback; an empty label on older builds) |

- [ ] Size a new rule's magnitude against the tenant's *actual current* thresholds, not the `0/25/50/75/100` default. Check what's configured before picking a number.

### F. What a rule can see, and what writes it

- **Time.** `now()` is the real UTC clock, read on every call; there is no way to inject one in the app. Durations take hours, minutes, seconds and milliseconds only (`duration('30d')` does not compile), `<=` includes the boundary, and a window moves only when something re-evaluates the entity. Time-window rules are in [rule-library.md](references/rule-library.md) section B, with the timestamp each activity type uses for `occurredTime`.
- **Logs.** Only the newest 1,000 activity logs (default list order, by the log's internal id) are loaded, so an old event can look like "never happened". Soft-deleted logs are excluded. The rating engine's own `RISK_RATING` logs are part of the list. Activity `annotations` are always empty inside a rule. The in-app preview JSON carries only the newest 50 logs, so build your own fixture when a rule counts events.
- **Relationships.** Only relationships where this entity is the source are loaded, with `type`, `sourceEntity` and `targetEntity`; `displayName` and `entityType` are empty.
- **Cost.** Every evaluation compiles every rule with no cache, and saving compiles them too. A large lookup table (thousands of entries) makes a rule tens of kilobytes and costs milliseconds per entity; store a derived value at import time instead.
- **No helpers.** No `math.*`, no list max, min or sum, no `cel.bind`. The strings and sets extensions and optional types are available.
- **Which actions write an activity log** (so which signals a rule can rely on), as at December 2026:

  | Action | Activity log |
  |---|---|
  | Workspace created | One `FORM_CREATED` log per form, linked to every entity attached at creation |
  | Form added to an existing workspace, entity attached later, form submitted | None |
  | Screening, identity verification, identity research or banned persons check completes | A log of that type, with its own payload branch |
  | Risk rating evaluated | A `RISK_RATING` log with per-rule results |
  | Custom activity, unusual activity report or suspicious matter report recorded (UI or API) | A log of that type |

  The `FORM_CREATED` log records that a workspace was opened with a form, never a result or an outcome. Workspace and form signals are easy to misjudge, so name the exact log a rule relies on and check that the customer's workflow really writes it.

---

## 4. Testing: the gate the app doesn't enforce for you

Saving a rule proves it compiles to an integer and nothing more.  Two paths exist, and both run BNDRY's real evaluation:

1. **In-app Test Expression** (Settings, Risk Rating, per rule). It compiles the expression and, if a test entity is selected, evaluates it against a real `EntityEvaluationInput`. **This is optional, not gated before Save**: the Save button has no dependency on it having been run or having passed. Treat running it as a mandatory personal step.
   - Test against **at least two entities**: one expected to match the condition, one expected not to. A rule that is only ever tested against the positive case can hide a broken negative branch indefinitely.
   - If the rule set uses time windows (recent activity, tier reversion), also test an entity that sits **right at each duration boundary**: a qualifying event a day or two past a window's edge, not just clearly inside or clearly outside. That is exactly where a mismatched or partially duplicated guard (3.B) breaks.
   - The preview panel's "Evaluation Input JSON" renders field names in snake_case for readability, but the expression itself must use camelCase. Don't copy a field name straight out of the preview.
   - Read the `cost` too: 0 with a cost near 10 means a completeness guard short-circuited (a field is missing on the entity); a run that reached the logic costs in the hundreds.
   - For a categorical rule, cover each branch on one entity by changing its inputs between runs: the floor, each override alone, the top band with no override, an incomplete input.
   - The panel preview carries only the newest 50 logs (see 3.F), and the clock is the real clock, so build a window test from a fixture whose dates are set relative to today.
   - Test Expression never writes a rating. The stored rating changes only when an evaluation runs, so compare before and after at identical inputs.
2. **The REST API.** `POST /v1alpha/tenants/current:validateCelExpression` takes `{"expression": "...", "evaluationInput": {...}}`, so a script can run a rule against a fixture file you control, as many times as needed, with no write to any entity. See [references/api-automation.md](references/api-automation.md). [templates/example-entity.json](templates/example-entity.json) is a minimal fixture and [templates/example-rules.json](templates/example-rules.json) shows a rule that passes and two that fail.

A **live evaluation** (`:evaluate`, see [references/api-automation.md](references/api-automation.md)) is a pass only when the result lists as many rules as are enabled and every enabled rule has `success: true`. A 200 response with zero rules run, or with failed rules whose zero contribution hides in the total, is not a pass.

**Passing** means every rule compiles, every rule evaluates without error on each fixture, and every fixture's total matches the value you worked out by hand, including the boundary fixtures. A rule that returns 0 on every fixture has not been tested.

---

## 5. Audit phase (`--audit`)

1. **Run every rule through Test Expression or `validateCelExpression`** (section 4) against at least one entity that should match and one that should not.
2. Walk every enabled rule against **3.B** (the silent wrong-result traps) manually. These produce no error, no log entry, nothing a compile check can catch.
3. Pull recent `RISK_RATING`-type activity log entries for a sample of entities and check for rules with `success == false`. A rule that has been silently failing (and contributing `0`) since it was written won't show up any other way (3.C).
4. Check the rating level array is in ascending threshold order, and that no rule set can produce a total above the top threshold (3.E).
5. Diff every `customFieldValues['group']['key']` literal in the rules against the tenant's custom field JSON. A key the schema doesn't define can never hold a value, so every branch that reads it is dead, with no error to show for it.
6. Flag any rule that can return a negative number, any sub-expression repeated across rules, and any description that disagrees with its expression's arithmetic. Enumerate the totals the set can actually produce against the thresholds and report levels that are unreachable.
7. For each violation, report: **rule title or location**, **severity** (A compile or type, B silent wrong result, C authoring convention, D level ordering), and the **fix**, citing the relevant subsection above.

---

## 6. Output

**Every expression handed back must be complete and literal, never a template with a placeholder referencing another block.** If two rules share a condition, write it out in full inside *every* rule that uses it. Placeholder text isn't CEL and fails at Save with "expression does not return number". Hand rules over as JSON in the shape the tenant setting stores, `{"rules":[{"title","description","expression","enabled"}]}`, generated from the exact text you tested.

- **Converting a customer's own written methodology**: once the rules are built and tested, the customer usually needs a second, separate deliverable, a plain-language explanation they can read without knowing CEL. Use [references/customer-explanation-template.md](references/customer-explanation-template.md): it covers structure, how to pick a worked example per rule, and what to leave out. Don't skip the worked examples; a rule explained only in the abstract, even in plain English, lands worse with a non-technical reader than the same rule with one concrete number or date attached.
- **Build mode**: before delivering, test every new rule (section 4) and fix every failure. Then output the complete `expression` string, plus a one-line rationale, plus which of the 3.B guards it needed and why.
- **Edit mode**: apply the change directly if a file or target is given; otherwise output the modified expression. Same test pass before handing it back.
- **Audit mode**: findings table grouped by severity per 5.7.
- **API automation** (evaluating entities, creating test activity): [references/api-automation.md](references/api-automation.md).

In every mode, end by reminding the user that the deliverable isn't done until it has also been through Test Expression in the app against a positive and a negative case, because that is the check that tells you whether the rule matches the *right* entities.
