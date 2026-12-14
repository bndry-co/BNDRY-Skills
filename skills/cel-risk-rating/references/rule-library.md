# Risk rule library

A base library of risk rules to copy and adapt: entity-attribute rules (E1 to E18) and time-window
rules (W1 to W14). Lists, thresholds, scores and activity type names are placeholders; the
customer's methodology sets the real ones.

**Verification.** Every rule below was compiled and evaluated against BNDRY's CEL engine on 2026-12-02, on synthetic entities, including each boundary named in the text. A time-window rule depends on the date you run it, so re-test one with fixtures dated relative to today. A rule you adapt needs the same treatment (see SKILL.md section 4), and a change to `EntityEvaluationInput` can change a rule's behaviour.

## How to use this library

- Each rule returns an integer and is a complete literal expression. Paste it as one rule, then change
  the lists, thresholds and scores. Multi-line layouts are for reading; CEL ignores the line breaks.
- One rule, one signal. Keep "value not recorded" as its own rule, separate from any banding rule, so
  the customer can see and tune it.
- Decide with the customer what an unknown scores. A missing or unmatched value scores 0 silently,
  which ranks unknowns alongside the safest entities (see E1b and E6).
- Every field a rule reads must exist on `this.entity` or `this.activityLogs`. Confirm the path in
  [entity-evaluation-input-fields.md](entity-evaluation-input-fields.md) first.
- Check where an attribute lives before inventing a custom field for it: a standard field, an
  annotation, an external id, a custom field (filled only by a manual form sync), a tag, or an
  activity log.

## 0. Facts the rules depend on

Enums compare as integers.

| Field | Values |
|---|---|
| `riskDetails.riskStatus` | 1 active, 2 pending review, 3 suspended, 4 offboarded, 5 inactive |
| `company.type` | 1 public, 2 private, 3 non-profit, 4 governmental, 5 association |
| `trust.type` | 1 special disability, 2 deceased estate, 3 hybrid, 4 fixed, 5 discretionary, 6 cash management unit, 7 public unit |
| `relationship.type` | 1 director of, 3 shareholder of, 5 beneficial owner of, 7 owner of, 9 UBO of, 11 employee of, 13 supplier of, 15 authorised representative of, 17 customer of, 40 and up trust roles, 70 family, 71 friend; each odd value has an inverse at value + 1 |
| `ActivityType` | 4 risk rating, 5 unusual activity report, 6 suspicious matter report, 7 custom, 9 form created (14 values in all; see the schema tree for the rest) |

- Residential addresses are postal addresses: `regionCode`, `administrativeArea`, `locality`,
  `sublocality`, `postalCode` read directly. `contactInfo` is always present at evaluation, so no
  address means an empty list.
- Relationships: only rows where this entity is the **source** are loaded. `type`, `sourceEntity` and
  `targetEntity` are populated; `displayName` and `entityType` are empty.
- `externalIds` is nil unless an id exists. Custom keys are in `externalIds.custom`.
- Tags: `tagTypes/screening` ids are `pep_match`, `pep_former`, `pep_linked`, `sanctions_match`,
  `sanctions_former`, `adverse_media`, `regulatory_enforcement`, `profile_of_interest`, `soe_match`,
  `gri_match`, `ins_match`, `no_match`. `tagTypes/idDocumentVerificationStatus` ids are `pass` and
  `fail`.
- Custom field values are dyn. Numbers are doubles: comparing one to an int literal works, but
  arithmetic with an int literal compiles and throws at runtime, so write `50000.0`. A value cleared
  through the API can be `null`; comparing, `string()`, `in` and `toTimestamp()` on it throw, so guard
  with `!= null` (a boolean `== true` is the one safe case).
- There is no `math.*`, no list max, min or sum, and no `cel.bind` (each is a compile error).
  Available: the strings extension, sets (`sets.intersects`), and optional types
  (`this.entity.?annotations['k'].orValue('')`).
- A missing map key (`annotations['k']`, `customFieldValues['g']['k']`) throws. Test with `in` first.

## A. Entity-attribute rules

**E1. Residential state in a list, any address.** The field is free text, so add synonyms.

```
this.entity.contactInfo.residentialAddresses.exists(a, a.administrativeArea.trim().upperAscii() in ['STATE A', 'STATE B']) ? 5 : 0
```

**E1b. No residential address.**

```
has(this.entity.individual) && this.entity.contactInfo.residentialAddresses.size() == 0 ? 10 : 0
```

**E2. Postcode in a list, first address.** Postcodes are strings. The size guard is mandatory,
because a literal `[0]` on an empty list throws.

```
this.entity.contactInfo.residentialAddresses.size() > 0 && this.entity.contactInfo.residentialAddresses[0].postalCode in ['1111', '2222'] ? 5 : 0
```

**E3. Suburb in a list, first address (sublocality, else locality).**

```
this.entity.contactInfo.residentialAddresses.size() > 0
&& [this.entity.contactInfo.residentialAddresses[0]].map(a, (a.sublocality != '' ? a.sublocality : a.locality).trim().upperAscii())[0]
   in ['SUBURB A', 'SUBURB B'] ? 5 : 0
```

Lookup-table form, scoring each suburb separately (an unmatched or missing suburb scores 0
silently):

```
[{"SUBURB A": 4, "SUBURB B": 9}].map(m, [(this.entity.contactInfo.residentialAddresses.size() > 0 ? (this.entity.contactInfo.residentialAddresses[0].sublocality != '' ? this.entity.contactInfo.residentialAddresses[0].sublocality : this.entity.contactInfo.residentialAddresses[0].locality) : '').trim().upperAscii()].map(s, s in m ? m[s] : 0)[0])[0]
```

Which of `sublocality` and `locality` holds the suburb depends on how addresses were imported. Table
size drives cost (see "Cost" below).

**E4. Country outside home.** Blank is excluded on purpose.

```
this.entity.contactInfo.residentialAddresses.exists(a, a.regionCode != '' && a.regionCode != 'AU') ? 10 : 0
```

Individual-field variant:

```
has(this.entity.individual) && this.entity.individual.residenceCountry != '' && this.entity.individual.residenceCountry != 'AU' ? 10 : 0
```

**E5. Nationality or citizenship.**

- High-risk list: `has(this.entity.individual) && this.entity.individual.nationality in ['XX', 'YY'] ? 20 : 0`
- Any citizenship outside home: `has(this.entity.individual) && this.entity.individual.citizenshipCountry.exists(c, c != 'AU') ? 5 : 0`
- None recorded: `has(this.entity.individual) && this.entity.individual.citizenshipCountry.size() == 0 ? 3 : 0`

**E6. Occupation.** `trim()` strips the edges only, and free text gives false negatives.

- List: `has(this.entity.individual) && this.entity.individual.occupation.trim().upperAscii() in ['OCCUPATION A', 'OCCUPATION B'] ? 4 : 0`
- Keyword: `has(this.entity.individual) && ['KEYWORD A','KEYWORD B'].exists(k, this.entity.individual.occupation.upperAscii().contains(k)) ? 4 : 0`
- Not recorded (including placeholders): `has(this.entity.individual) && this.entity.individual.occupation.trim().upperAscii() in ['', 'N/A', 'REQUIRED'] ? 5 : 0`

**E7. Employer missing.** `has(this.entity.individual) && this.entity.individual.employer.trim() == '' ? 2 : 0`

**E8. Company and trust attributes.**

- Industry keyword: `has(this.entity.company) && this.entity.company.industry.lowerAscii().contains('keyword') ? 15 : 0`
- Company type: `has(this.entity.company) && this.entity.company.type == 2 ? 3 : 0`
- Trust type: `has(this.entity.trust) && this.entity.trust.type == 5 ? 10 : 0`
- No settlor (the field is spelled `settler`): `has(this.entity.trust) && this.entity.trust.settler.trim() == '' ? 5 : 0`
- No director contact: `has(this.entity.company) && !this.entity.company.contacts.exists(c, c.role.lowerAscii() == 'director') ? 5 : 0`
- Registered address abroad: `has(this.entity.company) && this.entity.contactInfo.registeredBusinessAddresses.exists(a, a.regionCode != 'AU') ? 10 : 0`
- Registered under a year ago: `'ABN' in this.entity.registration && has(this.entity.registration['ABN'].registrationDateTime) && now() - this.entity.registration['ABN'].registrationDateTime < duration('8760h') ? 5 : 0`

The registration map key is whatever the tenant's entities carry. The examples use `ABN`; check a real entity's JSON before relying on it.

**E9. Confirmed screening tags.** A tag is present or absent, so it can never score "per instance",
and tags have no date, so they cannot be windowed.

```
this.entity.tags.exists(t, t.tagType == 'tagTypes/screening' && t.tagDefinitionId in ['pep_match', 'pep_linked']) ? 10 : 0
```

ID verification failed:

```
this.entity.tags.exists(t, t.tagType == 'tagTypes/idDocumentVerificationStatus' && t.tagDefinitionId == 'fail') ? 10 : 0
```

**E10. Risk status and stored rating.**

- Status: `this.entity.riskDetails.riskStatus in [2, 3] ? 5 : 0`
- Stored label: `this.entity.riskDetails.riskRating == 'HIGH' ? 5 : 0`. The label is the previous evaluation's
  output, so it is empty before the first run. The levels UI uppercases labels on save; labels created
  through the API keep their case.

**E11. Relationships.** Outgoing relationships only.

- `this.entity.entityRelationships.exists(r, r.type in [11, 12]) ? 5 : 0`
- `this.entity.entityRelationships.size() >= 2 ? 5 : 0`

**E12. Identifiers and annotations.**

- Custom external key present: `has(this.entity.externalIds) && 'key' in this.entity.externalIds.custom ? 0 : 3`
- Registration present: `'ABN' in this.entity.registration ? 0 : 5`
- Annotation value: `'tier' in this.entity.annotations && this.entity.annotations['tier'].upperAscii() in ['TIER A','TIER B'] ? 4 : 0`

**E13. Contact details.**

- No email: `this.entity.contactInfo.emailAddress.size() == 0 ? 2 : 0`
- Company with no website: `has(this.entity.company) && this.entity.contactInfo.website.size() == 0 ? 2 : 0`

**E14. Custom field: select, checkbox, boolean.** The presence test is group, then key, then
`!= null`. `int()` on non-numeric option text throws.

- Select in a set: `'g' in this.entity.customFieldValues && 'sel' in this.entity.customFieldValues['g'] && this.entity.customFieldValues['g']['sel'] != null && string(this.entity.customFieldValues['g']['sel']) in ['3','4'] ? 6 : 0`
- Select whose options are integer text, used as points: `'g' in this.entity.customFieldValues && 'sel' in this.entity.customFieldValues['g'] && this.entity.customFieldValues['g']['sel'] != null ? int(this.entity.customFieldValues['g']['sel']) : 0`
- Checkbox with options: `'g' in this.entity.customFieldValues && 'chk' in this.entity.customFieldValues['g'] && this.entity.customFieldValues['g']['chk'] != null && 'a' in this.entity.customFieldValues['g']['chk'] ? 5 : 0`
- Boolean: `'g' in this.entity.customFieldValues && 'flag' in this.entity.customFieldValues['g'] && this.entity.customFieldValues['g']['flag'] == true ? 5 : 0`

**E15. Custom field: number.** Use `50000.0`, not `50000`, in arithmetic.

- Threshold: `'g' in this.entity.customFieldValues && 'num' in this.entity.customFieldValues['g'] && this.entity.customFieldValues['g']['num'] != null && this.entity.customFieldValues['g']['num'] >= 100000 ? 10 : 0`
- Scaled: `'g' in this.entity.customFieldValues && 'num' in this.entity.customFieldValues['g'] && this.entity.customFieldValues['g']['num'] != null ? int(this.entity.customFieldValues['g']['num'] / 50000.0) : 0`

**E16. Custom field: date older than a period.** `toTimestamp()` accepts a date string or a
year, month, day object.

```
'g' in this.entity.customFieldValues && 'date' in this.entity.customFieldValues['g'] && this.entity.customFieldValues['g']['date'] != null && now() - toTimestamp(this.entity.customFieldValues['g']['date']) > duration('8760h') ? 5 : 0
```

**E17. New entity (under 90 days).** `now() - this.entity.createTime <= duration('2160h') ? 5 : 0`

**E18. Optional access without guards.** `this.entity.?annotations['tier'].orValue('') == 'Gold' ? 1 : 0`

## B. Time-window rules (events and workspaces)

### Clock facts

- `now()` takes no arguments and returns the real UTC wall clock, read on every call. Bind it once
  with `[now()].map(n, ...)[0]` for one consistent instant. A rule cannot inject a clock, and the in-app Test Expression uses the real clock.
- Time zone is UTC unless a getter is passed a zone name, for example `now().getHours('Australia/Sydney')`.
- Getter bases: `getMonth()` is 0 to 11, `getDayOfMonth()` is 0-based, `getDate()` is 1-based,
  `getDayOfWeek()` has 0 as Sunday.
- Durations accept hours, minutes, seconds and milliseconds. `duration('30d')` and `duration('4w')`
  are compile errors. Hour values: 7d = 168h, 14d = 336h, 4w = 672h, 30d = 720h, 60d = 1440h,
  90d = 2160h, 180d = 4320h, 365d = 8760h, 2y = 17520h, 5y = 43800h. These are fixed hour counts, not
  calendar months, so a leap day pushes a 24-month-old event out.
- `<=` includes the boundary: an event exactly at the window edge counts with `<=` and not with `<`.
- There is no sum, max, min or distinct. Use `filter().size()`, `exists`, and bucket counts
  multiplied by weights.
- Windows move only when something re-evaluates the entity: a rating changes with time without any data change, but only once an evaluation runs. Confirm how your tenant's evaluations are triggered, and don't assume a schedule.

### Which timestamp

- `occurredTime` is the incident date (midnight UTC) for unusual-activity and suspicious-matter
  reports, the `activityTime` for custom activities, and the creation time for everything else.
- `createTime` is when the record was written.
- An old backfilled event with a past `activityTime` still counts as new for the newest-1,000 cap.

### Limits of what rules can see

- Only the newest 1,000 activity logs are loaded (the default list order is by the log's internal id,
  descending, not by `occurredTime`). Soft-deleted logs are excluded. A rating run writes its own risk
  rating log, which later evaluations see.
- Activity annotations are always empty inside a rule.
- A custom activity has no structured amount field. To score by amount, use one activity type per
  band and count types (W2, W3).
- A log outside the 1,000-log view looks like "never happened" (see W7).

`<X>` below stands for the event filter `a.type == 7 && a.activityLogType == 'activityLogTypes/x'`;
the rules are written out in full. Verify the exact type name per tenant.

**W1. Any event in the last N days.**

```
this.activityLogs.exists(a, a.type == 7 && a.activityLogType == 'activityLogTypes/x' && now() - a.occurredTime <= duration('720h')) ? 10 : 0
```

Strict variant, which excludes future-dated events (otherwise an event dated in the future counts as
"within 30 days"):

```
this.activityLogs.exists(a, a.type == 7 && a.activityLogType == 'activityLogTypes/x' && a.occurredTime <= now() && now() - a.occurredTime <= duration('720h')) ? 10 : 0
```

Use `a.createTime` for "logged recently":

```
this.activityLogs.exists(a, a.type == 7 && a.activityLogType == 'activityLogTypes/x' && now() - a.createTime <= duration('720h')) ? 10 : 0
```

**W2. Count in a window at or above K, flat points.**

```
this.activityLogs.filter(a, a.type == 7 && a.activityLogType == 'activityLogTypes/x' && now() - a.occurredTime <= duration('672h')).size() >= 10 ? 10 : 0
```

Test cases to run: exactly K in the window scores; K minus 1 does not; K with one just over the
window does not; the oldest just inside the window does; a different type does not; no logs scores 0.

**W3. Points per event, capped.**

```
[this.activityLogs.filter(a, a.type == 7 && a.activityLogType == 'activityLogTypes/x' && now() - a.occurredTime <= duration('2160h')).size()].map(n, (n > 3 ? 3 : n) * 4)[0]
```

An uncapped `.size() * 10` distorts the score distribution; cap it unless the customer wants that.

**W4. Recency decay.**

- Steps (30 days scores 10, 90 days 5, older 2, never 0):

```
[this.activityLogs.filter(a, a.type == 7 && a.activityLogType == 'activityLogTypes/x')].map(l, l.exists(a, now() - a.occurredTime <= duration('720h')) ? 10 : (l.exists(a, now() - a.occurredTime <= duration('2160h')) ? 5 : (l.size() > 0 ? 2 : 0)))[0]
```

- Per-event buckets (5 each within 30 days, 3 each to 90 days, 1 each to 180 days):

```
this.activityLogs.filter(a, a.type == 7 && a.activityLogType == 'activityLogTypes/x' && (now() - a.occurredTime) <= duration('720h')).size() * 5 + this.activityLogs.filter(a, a.type == 7 && a.activityLogType == 'activityLogTypes/x' && (now() - a.occurredTime) > duration('720h') && (now() - a.occurredTime) <= duration('2160h')).size() * 3 + this.activityLogs.filter(a, a.type == 7 && a.activityLogType == 'activityLogTypes/x' && (now() - a.occurredTime) > duration('2160h') && (now() - a.occurredTime) <= duration('4320h')).size() * 1
```

**W5. First occurrence older than N (tenure).** Scores when any event is more than a year old.

```
this.activityLogs.exists(a, a.type == 7 && a.activityLogType == 'activityLogTypes/x' && now() - a.occurredTime > duration('8760h')) ? 5 : 0
```

**W6. Dormant: had activity, none in the last 14 days.** A never-active entity returns 0; use W7.

```
[this.activityLogs.filter(a, a.type == 7 && a.activityLogType == 'activityLogTypes/x')].map(l, l.size() > 0 && !l.exists(a, now() - a.occurredTime <= duration('336h')))[0] ? 5 : 0
```

**W7. Never had a type.**

```
!this.activityLogs.exists(a, a.type == 7 && a.activityLogType == 'activityLogTypes/z') ? 5 : 0
```

**W8. Burst: K within any N-day span.** The worst case is quadratic; prefer W2 unless the burst can
start on any date. This form scores 10 when any two events fall within 30 days of each other.

```
[this.activityLogs.filter(a, a.type == 7 && a.activityLogType == 'activityLogTypes/x')].map(l, l.exists(a, l.filter(b, b.occurredTime >= a.occurredTime && b.occurredTime - a.occurredTime <= duration('720h')).size() >= 2))[0] ? 10 : 0
```

**W9. Workspace opened or form created in a window.**

- By form definition (stable): `this.activityLogs.exists(a, a.type == 9 && a.formDefinition == 'formDefinitions/f1' && now() - a.occurredTime <= duration('720h')) ? 10 : 0`
- By display name: `this.activityLogs.exists(a, a.type == 9 && has(a.payload.formCreated) && a.payload.formCreated.formDisplayName == 'Review' && now() - a.occurredTime <= duration('720h')) ? 10 : 0`
- Count of workspaces' forms, 10 each: `this.activityLogs.filter(a, a.type == 9 && a.workspace != '' && now() - a.occurredTime <= duration('720h')).size() * 10`

What writes these logs: a form-created log is written once per form (linked to every entity attached at creation), **at
workspace creation only**. Adding a form or an entity to an existing workspace writes nothing, and form
submission writes nothing, so the log carries no outcome. A workspace with two forms counts twice. The
display name is a snapshot at creation, so a rename affects only new logs. The `formDefinition` id is
the stable key, which ties the rule to that template: recreating or duplicating the template breaks
the rule.

**W10. Reports by incident date versus logged date.**

```
this.activityLogs.filter(a, a.type in [5, 6] && now() - a.occurredTime <= duration('720h')).size() * 10
```

Swap `occurredTime` for `createTime` to score by "logged in the window". Under the incident-date
form, a report lodged today about an old incident scores 0.

**W11. Escalation: last N days higher than the N before.** The double brackets matter.

```
[this.activityLogs.filter(a, a.type == 7 && a.activityLogType == 'activityLogTypes/x')].map(l, [[l.filter(a, now() - a.occurredTime <= duration('720h')).size(), l.filter(a, now() - a.occurredTime > duration('720h') && now() - a.occurredTime <= duration('1440h')).size()]].map(c, c[0] >= 1 && c[0] > c[1])[0])[0] ? 10 : 0
```

**W12. Entity age.** `now() - this.entity.createTime > duration('2160h') ? 5 : 0`

**W13. Activity volume excluding the engine's own logs.**
`this.activityLogs.filter(a, a.type != 4 && now() - a.occurredTime <= duration('720h')).size()`

**W14. Calendar month or local day.**
`this.activityLogs.filter(a, a.type == 7 && a.occurredTime.getFullYear() == now().getFullYear() && a.occurredTime.getMonth() == now().getMonth()).size()`
For local days, pass a zone name to `getDate`, `getMonth` and `getFullYear`.

**Amount thresholds on custom activities.** There is no amount field. Use one activity type per
amount band and count types (W2, W3). Parsing free-text `comments` is possible but fragile.

Every windowed rule's description should say: the window is in hours and relative to `now()`; it moves
only on the next evaluation; it counts the newest 1,000 logs only; and future-dated events count
unless guarded.

## Cost

Each evaluation compiles every rule, with no cache, and saving compiles every rule too. Lookup tables
of thousands of entries make rules tens of kilobytes and cost milliseconds per entity. Prefer storing a
derived value at import time over embedding a large table in a rule.
