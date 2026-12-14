# `EntityEvaluationInput` field reference

Every CEL risk rule compiles against a single root variable `this`, bound to `EntityEvaluationInput`, which has two parts: `this.entity` (an `Entity`) and `this.activityLogs` (a list of `ActivityLog`).

Both are camelCase in an expression, never snake_case, no matter what the "Evaluation Input JSON" preview panel in the Settings UI shows. That panel renders snake_case, which is a UI mismatch, not a hint to copy from.

Verify an unusual path against the schema tree in the Test Expression panel before shipping a rule that leans on it. This file is a point-in-time transcription, not a live schema.

## `this.entity.*`

`Entity`

| Path | Type | Notes |
|---|---|---|
| `this.entity.name` | string | resource name |
| `this.entity.displayName` | string | max 63 |
| `this.entity.individual` | `Individual` | one branch of a `oneof` (required — exactly one of individual/company/trust is set) |
| `this.entity.company` | `Company` | ″ |
| `this.entity.trust` | `Trust` | ″ |
| `this.entity.contactInfo` | `ContactInfo` | |
| `this.entity.registration` | `map<string, RegistrationDetails>` | |
| `this.entity.riskDetails` | `RiskDetails` | see below |
| `this.entity.entityRelationships` | `repeated EntityRelationship` | |
| `this.entity.externalIds` | `ExternalIds` | nil unless an id exists; exposes `cherryhub` (the loyalty-system id) and a `custom` map of string keys |
| `this.entity.tags` | `repeated Tag` | `tagType` + `tagDefinitionId`, see Tags below |
| `this.entity.customFieldSettingRevision` | string | tenant custom-field schema version in use |
| `this.entity.customFieldValues` | `map<string, google.protobuf.Struct>` | tenant custom fields — see caveat below |
| `this.entity.createTime` / `updateTime` / `purgeTime` | `Timestamp` | read-only |
| `this.entity.annotations` | `map<string, string>` | free-form key/value pairs; read with `'k' in this.entity.annotations` first, since a missing key throws |
| `this.entity.etag` | string | max 256 |

**Oneof guard — use `has()`.** `this.entity` carries exactly one of `individual` / `company` /
`trust`. Reading `this.entity.individual.givenName` on a Company entity does **not** error — it
silently returns `Individual`'s zero value (empty string), so an ungated rule quietly evaluates as
if the field were blank rather than "not applicable." Any rule scoped to one entity subtype should
open with `has(this.entity.individual)` (or the equivalent branch) before drilling in.

### `Entity.RiskDetails`

| Path | Type | Notes |
|---|---|---|
| `this.entity.riskDetails.riskStatus` | enum `RiskStatus` | |
| `this.entity.riskDetails.riskStatusReason` | enum `RiskStatusReason` | |
| `this.entity.riskDetails.riskRating` | string, max 50 | the **tenant-configured label** written back by the last evaluation |

**Comparing against `riskDetails.riskRating` is case-sensitive and tenant-specific — verify the
exact string from Settings → Risk Rating Levels, don't assume casing.** Labels may be all-caps, title case or anything else the tenant typed. This field is also the way to implement "stays elevated until N days of
inactivity" without needing to verify an unbounded chain of past activity — see the
state-carrying-condition pattern in
[example-expressions.md](example-expressions.md), since a rule can read the entity's *own*
previous result instead of re-deriving history from scratch every time.

The label is chosen by walking the tenant's levels in stored order and taking the first whose
threshold is at or above the total (thresholds are inclusive ceilings). A total above the last
threshold rates as the last level on current BNDRY releases; older builds matched nothing and wrote an
empty string to `riskRating`.

### Tags — `this.entity.tags[i].tagType`, `.tagDefinitionId`

Tag types are fixed by the platform, not defined per tenant. `tagTypes/screening` holds screening
outcomes an analyst confirms on a screening result: confirm-match writes the matching tag,
confirm-no-match writes `no_match`, and nothing writes these tags automatically. Definition IDs:
`pep_match`, `pep_former`, `pep_linked`, `sanctions_match`, `sanctions_former`, `adverse_media`,
`regulatory_enforcement`, `profile_of_interest`, `soe_match`, `gri_match`, `ins_match`, `no_match`.
`tagTypes/idDocumentVerificationStatus` holds `pass` / `fail`, written by the identity-verification
workflow. A tag proves a human confirmed a match and nothing more: no tier, amount or date. The
whole check is `this.entity.tags.exists(t, t.tagType == 'tagTypes/screening' && t.tagDefinitionId
== 'sanctions_match')`; a `has(this.entity.tags)` in front adds nothing, since `exists()` on an
empty list is `false`. The same confirm action also writes the annotations
`<TYPE>_SCREENING_ACTIVITY_LOG` and `<TYPE>_SCREENING_MATCH_ID`; read the tag, not those.

### `Entity.Individual` — `this.entity.individual.*`

`title` (max 25) · `givenName` (max 256) · `middleName` (max 256) · `familyName` (max 256) ·
`birthDate` (`google.type.Date` — treat as a leaf, see WKT note below; `year >= 1900` constraint) ·
`birthPlace` (max 256) · `gender` (enum) · `nationality` (2-letter pattern `^[A-Z]{2}$`) ·
`residenceCountry` (same pattern) · `citizenshipCountry` (repeated, same pattern per item) ·
`occupation` (max 256) · `employer` (max 256) · `alias` (max 256) · `governmentId`
(map, **deprecated** — still present in the schema tree with no visual deprecation marker, don't
build new rules against it).

### `Entity.Company` — `this.entity.company.*`

`type` (enum `CompanyType`, required) · `industry` (max 256) · `contacts` (repeated `Contact`:
`role`, `displayName`, `contactType`, `emailAddress`, `phoneNumber`).

### `Entity.Trust` — `this.entity.trust.*`

`type` (enum `TrustType`) · `trust` · `settler` · `trustee` · `deed` (all string, max 256).

### `Entity.ContactInfo` — `this.entity.contactInfo.*`

`telephone`, `businessTelephone`, `emailAddress`, `primaryContacts`, `website` (all
`repeated string`); `registeredBusinessAddresses`, `principalBusinessAddresses`,
`residentialAddresses` (all `repeated google.type.PostalAddress` — leaf WKT, see below).

`Entity.RegistrationDetails`, `Entity.EntityRelationship`, `Entity.ExternalIds` are also nested
under `Entity` — check the schema tree if a rule needs one of these; they are not transcribed here, to keep this file current for the paths people actually reach for.

### Enums compare as integers

A rule compares an enum field to a number. `gender == 'FEMALE'` is a compile error;
`string(gender) == 'FEMALE'` compiles and is always false.

| Field | Values |
|---|---|
| `individual.gender` | 0 unspecified, 1 male, 2 female, 3 other |
| `riskDetails.riskStatus` | 1 active, 2 pending review, 3 suspended, 4 offboarded, 5 inactive |
| `company.type` | 1 public, 2 private, 3 non-profit, 4 governmental, 5 association |
| `trust.type` | 1 special disability, 2 deceased estate, 3 hybrid, 4 fixed, 5 discretionary, 6 cash management unit, 7 public unit |
| `entityRelationships[i].type` | 1 director of, 3 shareholder of, 5 beneficial owner of, 7 owner of, 9 UBO of, 11 employee of, 13 supplier of, 15 authorised representative of, 17 customer of, 40 trustee of, 42 settlor of, 44 beneficiaries of, 46 protectors of, 48 trust administrator of, 70 family, 71 friend; each of these has an inverse at value + 1 |

Check the schema tree for the full list before relying on a value. Relationships are loaded only where this
entity is the source.

## `this.activityLogs[i].*`

`ActivityLog`. Note the `[0]`-style
index in the Settings schema tree is a placeholder for "any element" — real rules index with a
variable or a macro (`exists()`, `filter()`), not always literal `[0]`.

| Path | Type | Notes |
|---|---|---|
| `this.activityLogs[i].name` | string | resource name |
| `this.activityLogs[i].type` | enum `ActivityType` | required — check this before trusting a `payload` branch |
| `this.activityLogs[i].source` | enum `ActivitySource` | required |
| `this.activityLogs[i].payload` | `ActivityLogPayload` | required — `oneof data`, 17 branches, see below |
| `this.activityLogs[i].createTime` / `updateTime` / `occurredTime` / `deleteTime` / `purgeTime` | `Timestamp` | `occurredTime` resolution depends on `type` — see below |
| `this.activityLogs[i].entityNames` | `repeated string`, min 1 | |
| `this.activityLogs[i].entityDisplayNames` | `repeated string` | |
| `this.activityLogs[i].workspace` | string | |
| `this.activityLogs[i].formDefinition` / `form` | string | |
| `this.activityLogs[i].activityLogType` | string | resource name, not a label — see below |

**`occurredTime` is not always the creation timestamp — it depends on `type`.**
For `UNUSUAL_ACTIVITY_REPORT` and `SUSPICIOUS_MATTER_REPORT` it's the `incident_date` from
`report_details`. For `CUSTOM` it's `activity_time` from the custom activity payload — a real,
tenant-supplied business date, not when staff logged the record. For every other type, or when
none of the above dates are provided, it defaults to activity creation time. A rule doing
date-window math off `occurredTime` for a custom activity type is already using the right field by
default — the risk is the *opposite* direction: if staff leave the custom payload's date blank,
`occurredTime` silently falls back to creation time with no error, which can make a rule look wrong
when the actual problem is upstream data entry.

### `ActivityLogPayload` oneof

Four branches a rule commonly reads:

- `this.activityLogs[i].payload.bndryRiskRatingResult` → the risk rating result, with per-rule results
- `this.activityLogs[i].payload.rapidIdPepSanctionsResult` → PEP/sanctions screening result
- `this.activityLogs[i].payload.custom` → `CustomActivityLog` (`fileIds`, `comments`, `activityTime` (required Timestamp), `activityLogType`,
  `documentIds` — deprecated)
- `this.activityLogs[i].payload.unusualActivityReport`

13 further branches exist (17 in all) — check the schema tree for the full list before writing a rule against one not listed here.

**`activityLogType` is a resource name, never the display label — always verify, never guess.**
`ActivityType` (the fixed enum above: 14 values, 0 to 13) is platform-wide. Layered on top of it, tenants
can define their own custom activity types (for example a tenant's "High-value event") — these only
ever appear on `type == CUSTOM` (7) logs. The value stored in both
`this.activityLogs[i].activityLogType` and `this.activityLogs[i].payload.custom.activityLogType`
(same value, populated from the same source) is the `ActivityLogType` resource **name**
(`activityLogTypes/{id}`) — **never** the human-readable `label`
shown in the UI. That `name` is a slug of the label unless the creator passed `activity_log_type_id` (4-63 chars, `[a-z0-9-]`);
the UI never passes one, API callers may. Treat a slug as a first guess: look the name up per-tenant
with the activity types list (`GET /v1alpha/activityLogTypes?filter=<label>`, which fuzzy-filters on `label`) before hardcoding a
comparison — an unconfirmed resource name compiles and fails silently at runtime, exactly
the failure mode this skill exists to prevent. `ActivityLogType` itself is a bare `{name, label}`
pair with nothing else — no amount, category, or severity — so even a confirmed match only proves
"this kind of event was logged," never a magnitude.

**The single most important gotcha in this whole system** (confirmed against BNDRY's evaluation engine): **accessing an unset oneof branch does not error — it silently returns
that branch message's zero value.** `this.activityLogs[1].payload.rapidIdPepSanctionsResult.result.matchStatus`
evaluates cleanly to `0` (`MATCH_STATUS_UNSPECIFIED`) even when that activity log entry is actually
a `custom` or `unusualActivityReport` entry. A rule reading a specific `payload.<x>` branch without
first confirming `type`/which branch is populated will silently false-negative instead of erroring
— it looks like "no match found" when the real answer is "wrong record type, never checked."
Always guard with `has(this.activityLogs[i].payload.<branch>)` or an equivalent `type` check first.

## Well-known types

`google.protobuf.Timestamp` and `google.protobuf.Struct` behave as CEL timestamp and dyn values. The
Settings schema tree shows `google.type.Date` and `google.type.PostalAddress` as leaves, but a rule
can read their fields directly, and the library's rules do (verified):

- **Date** (`individual.birthDate`): `.year`, `.month`, `.day` are integers. An unset date reads
  `year` as 0 with no error, so guard with `has(this.entity.individual.birthDate)` first. Use
  `toTimestamp()` to turn a date into a timestamp (below).
- **Postal address** (`contactInfo.residentialAddresses`, `registeredBusinessAddresses`,
  `principalBusinessAddresses`): each element has `regionCode`, `postalCode`, `administrativeArea`,
  `locality`, `sublocality` and the other `PostalAddress` fields, all strings. The lists are empty
  when no address exists; an index on an empty list throws, so check `.size()` first.

## Custom fields (`this.entity.customFieldValues`)

`customFieldValues` is `map<string, google.protobuf.Struct>`, one Struct per group. What each
field kind stores:

- select and radio: the option's `value` string, never its label.
  `int(this.entity.customFieldValues['g']['k'])` works when the option values are integer text
  such as `"3"`; any other text throws `type conversion error from 'string' to 'int'`.
- number: a JSON number, which is CEL `double` at runtime, never `int`. Arithmetic mixing it with integer literals
  needs a cast (`double(25)` inline, or `int(...)` around the whole result), and the rule's
  overall result must still be `int`; forgetting the outer cast fails validation with the generic
  "expression does not return number".
- date: a `2006-01-02` string, which `toTimestamp()` converts directly.
- checkbox with options: a list of strings. text: a string.

Presence: a field left blank in the app is removed from the Struct, key and all, and a group with
no values loses its own key. So `'g' in this.entity.customFieldValues && 'k' in
this.entity.customFieldValues['g']` is the "has a value" test, in that order (`&&` short-circuits,
so the second check never runs on a missing group). The API also accepts `null` for a non-required
field. `int(null)`, `string(null)`, an ordering comparison, `in` and `toTimestamp()` on a `null` all
throw (a boolean `== true` is safe), so guard with `!= null` after the key test. Writes are validated against the tenant's
schema: unknown group or field keys are rejected, and select/radio values must be one of the
defined options. A rule that names a key the schema doesn't define reads a field that can never
hold a value, with no error to show for it.

## `now()` and `toTimestamp()` — custom BNDRY CEL functions

- **`now()`** — zero-arg, returns the real UTC wall-clock time at evaluation as a `Timestamp`, read on every call (bind it once with `[now()].map(n, ...)[0]` for one instant). There is no way to inject a clock in the app.
- **`toTimestamp(x)`** (also `x.toTimestamp()`) — returns a `Timestamp` from: a string in
  `2006-01-02`, `2006-01-02T15:04:05Z`, `2006-01-02T15:04:05-07:00` or `2006` form (a date custom
  field converts directly); a `google.type.Date` field that has a value; or a nested custom-field
  object with numeric `year`, `month` and `day`. Anything else throws. An unset `Date` field,
  including one read off the wrong `oneof` branch (`this.entity.individual.birthDate` on a
  company), fails with `toTimestamp() called on unsupported type: …` (the message names an internal type), so check
  `has()` first; the guarded form returns cleanly. A CEL map literal such as
  `{'year': 2020, 'month': 1, 'day': 2}` fails with the same error; write a literal
  date as a string instead.
