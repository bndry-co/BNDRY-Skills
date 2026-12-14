# Worked example expressions

Vetted patterns to copy from — each one demonstrates a specific correctness rule from the main
[SKILL.md](../SKILL.md) checklist. Verify every field path against the schema tree ([entity-evaluation-input-fields.md](entity-evaluation-input-fields.md)) before reusing —
these are patterns, not tenant-specific values.

## Entity-subtype guard

Reading a field on the wrong `oneof` branch of `this.entity` returns a silent zero value, never
an error (§3.B). Always guard subtype-specific access with `has()`:

```
has(this.entity.individual) && this.entity.individual.nationality != 'AU' ? 10 : 0
```

## Custom-field numeric comparison — the double-cast trap

`customFieldValues` numbers are always CEL `double` at runtime, never `int` — the outer result
still has to be cast to `int` for the rule to validate (§3.A):

```
int(this.entity.customFieldValues['personal']['netWorthAud'] > double(1000000) ? 30 : 0)
```

Note the cast wraps the whole ternary, not the comparison — the comparison itself is a `bool`,
fine on either side of `>`; it's the *rule's overall return value* that must be `int`.

## Activity-log scan with oneof-branch guard — the PEP/sanctions pattern

Never index a specific `activityLogs[N]` and read its `payload.<branch>` directly — an unset
branch degrades silently to a zero value (§3.B), which reads as "no match" when the real answer
is "wrong record type, never checked." Scan with `exists()` and guard each branch explicitly:

```
this.activityLogs.exists(a,
  has(a.payload.rapidIdPepSanctionsResult) &&
  a.payload.rapidIdPepSanctionsResult.result.matchStatus == 1
) ? 100 : 0
```

`matchStatus == 1` is `MATCH_STATUS_TRUE_POSITIVE` — check the exact enum values for whatever
screening integration a tenant actually has configured (§0) before reusing this number; a
different provider's result message will have different enum values entirely.

## Recent-activity-type check with time window

A common shape: "has an activity of type X happened within the last N days." Uses the activity
log's own `occurredTime` — no custom field needed if the triggering event is already logged as an
activity (§0b: prefer platform-generated signals). `720h` = 30 days (CEL duration literals don't
support a day unit):

```
this.activityLogs.exists(a,
  a.type == 6 &&
  (now() - a.occurredTime) <= duration('720h')
) ? 50 : 0
```

## Categorical methodology — one rule, ordered branches

When the methodology is *categorical* (highest matching tier wins) or a weighted composite
(factors × weights → band → severity floors), one rule per tier fights the engine's sum-then-look-up
model: independent rules overshoot when two tiers match, and the usual fix, negated copies of every
higher tier's condition inside every lower rule, puts the same guard text in N places. Write the
whole decision as one expression whose ternary chain is the priority order. First match wins, so no
exclusions are needed:

```
(
  'scoring' in this.entity.customFieldValues &&
  'factor_a' in this.entity.customFieldValues['scoring'] &&
  'factor_b' in this.entity.customFieldValues['scoring'] &&
  'factor_c' in this.entity.customFieldValues['scoring']
)
? [
    [
      int(this.entity.customFieldValues['scoring']['factor_a']),
      int(this.entity.customFieldValues['scoring']['factor_b']),
      int(this.entity.customFieldValues['scoring']['factor_c'])
    ]
  ].map(s,
    [s[0] * 40 + s[1] * 35 + s[2] * 25].map(base,
      [base <= 199 ? 1 : (base <= 349 ? 5 : 10)].map(band,
        (
          this.entity.tags.exists(t, t.tagType == 'tagTypes/screening' && t.tagDefinitionId == 'sanctions_match') ||
          s.exists(x, x == 5)
        )
        ? 10
        : (s.exists(x, x == 4) ? (band < 5 ? 5 : band) : band)
      )[0]
    )[0]
  )[0]
: 0
```

`[value].map(name, body)[0]` is the let-binding idiom: BNDRY's CEL environment has no `cel.bind`,
and this is the only way to name an intermediate (`s`, `base`, `band`) once and reuse it. The
completeness guard in front returns 0 for an entity missing any factor; three factors and the
thresholds here are illustrative.

Smells that a rule set is this pattern in disguise: a rule whose only job is to subtract other
rules' output so the sum lands on a band; the same completeness guard pasted into every rule;
several rules each recomputing the same weighted sum; lower-tier rules carrying negated copies of
higher-tier conditions. Consolidating is a pure refactor when the totals match on every input;
prove it by running both versions over a scenario set that hits every band edge and every override combination and comparing the totals.

Splitting into two rules, the band and the uplift above it (`final - band`), keeps the override
visible as its own line in the activity log at the cost of duplicating the guard and band table
once. Beyond two rules the duplication outweighs the visibility.

If per-tier rules are kept anyway, guard each lower tier against every higher tier's condition and
keep the duplicated condition textually identical across rules; a rule left out of sync after an
edit is how this form breaks (see the guard-duplication trap below).

## Attribute lookup-table pattern — not every rule is an activity/event check

Some methodologies rate risk off a static attribute matched against a named category list —
most commonly occupation. This is a distinct shape from every pattern above: no `activityLogs`
scan, no time window, just a chained match against `this.entity.individual.occupation` (a plain
`string`, free text — see [entity-evaluation-input-fields.md](entity-evaluation-input-fields.md)).
Exact string matching against free text is fragile; confirm with the customer whether occupation
is actually constrained to a picklist at their tenant (a FormKit `select`/`dropdown` on their
intake form) before relying on exact equality — if it's genuinely free text, this pattern needs
`.contains()`/`.matches()` fuzzy checks instead, and false negatives are a real risk to disclose:

```
has(this.entity.individual) && (
  this.entity.individual.occupation == 'Accountant' ||
  this.entity.individual.occupation == 'Auditor' ||
  this.entity.individual.occupation == 'Bookkeeper'
) ? 20 : 0
```

For a long category list, prefer `in` over a long `||` chain — same semantics, more readable:

```
has(this.entity.individual) && this.entity.individual.occupation in [
  'Accountant', 'Auditor', 'Bookkeeper', 'Business Consultant', 'Company Secretary'
] ? 20 : 0
```

## Sustaining a tier indefinitely without tracing unbounded history

A methodology that says "stays at this tier for N days after the last qualifying event, and that
window keeps resetting for as long as qualifying activity continues" sounds like it needs to trace
an arbitrarily long chain of past events, checking that no gap between consecutive events ever
exceeded N days, all the way back to whenever the tier was first triggered. CEL genuinely can't do
that in one `exists()`/`filter()` pass over `activityLogs` — there's no bounded way to verify an
unbroken chain of unknown length.

The way around it: don't re-derive the chain, read the entity's own current rating instead.
`this.entity.riskDetails.riskRating` already holds whatever label the *last* evaluation wrote back
— use it as the "was this already true" check, and let a lighter-weight trigger sustain it from
there:

```
this.activityLogs.exists(a,
  a.activityLogType == 'activityLogTypes/example-event' &&
  (now() - a.occurredTime) <= duration('720h')
) ||
(
  this.entity.riskDetails.riskRating == 'ELEVATED' &&
  this.activityLogs.exists(a,
    a.type == 9 && has(a.payload.formCreated) && a.payload.formCreated.formDisplayName == 'Onboarding review' &&
    (now() - a.occurredTime) <= duration('720h')
  )
)
```

A genuine qualifying event (the first branch) can elevate anyone into the tier on its own. A
lighter renewal signal (the second branch) can only *keep* someone there, gated on
`riskDetails.riskRating` already matching — it can never promote someone from scratch. Get this
gating backwards and the lighter signal alone becomes sufficient to trigger the tier, silently
starving whatever lower tier was supposed to handle it (see the guard-duplication trap below for
exactly this kind of bug once you copy the condition into a neighbouring rule).

The tradeoff to flag explicitly wherever this pattern is used: it only sees history as of the last
time an evaluation actually ran, since `riskDetails.riskRating` is itself an output of the previous
run, not live-derived. If nothing calls the evaluation for a while, the "already there" check can
read as stale even when the entity's real-world activity would have sustained the tier throughout —
worth a line in the rule's own `description` and in any customer-facing caveat about evaluation
frequency.

## The guard-duplication trap — an exact copy, not the same idea with fewer clauses

When a lower-tier rule's guard excludes a higher tier's condition (the per-tier form above), the
duplicate has to be the **entire** condition, character for character, not a shorter expression
that captures "the same idea". Suppose a lower-tier guard copies only half of a higher tier's
two-part condition: the existence check, without the accompanying recency check. The result isn't
"sometimes picks the wrong tier", it's worse. An entity whose qualifying event has aged past the
higher tier's own recency window, but is still inside the incomplete guard's wider window, matches
the *incomplete* guard, fails every other rule too, and falls through the entire rule set with no
category at all, landing on whatever the tenant's zero-total row resolves to rather than degrading
to the correct lower tier. Partial duplication is worse than no duplication, because it fails
exactly the entities a full re-read of the higher tier's rule would have caught. Check every
duplicated guard word for word against the rule it's copied from, not just "does this feel
equivalent."

## When *not* to write a rule — documenting a judgment-only tier

A methodology that explicitly disclaims a numerical scoring model (§0c) may have a tier defined by
several non-exclusive, collectively-weighed factors with no single one individually sufficient.
Don't invent a fake points system to force it into CEL. The correct output in build mode is a
plain note, not an expression:

> **Top tier** — not implemented as a CEL rule. The customer's policy explicitly states no numerical scoring model is used for this tier; it's assessed by a compliance officer weighing several factors together (for example source of funds, transaction patterns and screening results). Automating this would mean inventing
> weights the customer never specified. The crisp sub-triggers that *are* individually
> sufficient (e.g. a confirmed PEP match, a filed suspicious matter report) are covered
> by separate rules above; this note documents the gap for the remaining judgment-based criteria.

## A complete `Rule` object

```json
{
  "title": "PEP or sanctions match",
  "description": "AUSTRAC obligations require enhanced due diligence on any confirmed PEP or sanctions hit.",
  "expression": "this.activityLogs.exists(a, has(a.payload.rapidIdPepSanctionsResult) && a.payload.rapidIdPepSanctionsResult.result.matchStatus == 1) ? 100 : 0",
  "enabled": true
}
```
