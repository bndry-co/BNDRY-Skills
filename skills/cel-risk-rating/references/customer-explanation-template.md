# Explaining built rules back to the customer

Use this when the task started from a customer's own written methodology and the output needs to go back to a non-technical contact at that customer, not just into the tenant config. This is a different deliverable from the technical rules document (which keeps the literal CEL and the full caveat list). Write this one as a short, plain-language email with no CEL, no jargon and no internal ticket numbers.

## Structure

One short paragraph per rule or category, in the same order as the customer's own methodology. Each paragraph:

1. States what triggers it, in plain English, with no field names or expression syntax.
2. If the built rule deviates from what the customer originally described, says so plainly and gives the real reason, not "we changed it" with no explanation. Common real reasons: BNDRY has no structured field for the dollar amount the methodology names, so the rule uses a platform-generated proxy event instead; or a written "no cap" behaviour needed a specific mechanism to implement in CEL, worth naming honestly.
3. Ends with one concrete worked example, using specific numbers or dates, not the abstract rule restated. This is the single highest-value addition. An example is what makes a category's boundary behaviour click for a non-technical reader, so give every category one, not just the most complicated.

Close with only the caveats the customer needs to act on, not the technical ones from the internal document. Usually that is just one: a rating changes only when the entity is next evaluated, so someone or something has to trigger it. Leave out any internal bug or ticket references.

## Picking the worked example

Use whatever unit makes the rule's actual mechanism clearest without asking the reader to do calendar arithmetic in their head:

- For a simple single-trigger rule (fires once, no time window), one sentence is enough: "if a new customer's screening comes back with a confirmed match, they're rated High immediately."
- For a rule with one time window, a single before and after pair works: "a review workspace created on 1 March keeps them Medium until 31 March."
- For a rule with a **resetting or chaining window** (stays elevated as long as qualifying events keep happening), use day counts (day 0, day 50, day 110) rather than calendar dates. Real dates across month boundaries make the reader do the month-length arithmetic themselves, and the mechanism doesn't land. Day counts make it obvious on the first read.
- Always show what happens at the boundary, not just the happy path: what happens right as the window is about to lapse, and what happens the moment something renews it just in time.

## What not to include

- No CEL syntax, field paths or `expression` strings. That's the technical document's job.
- No internal bug or ticket references.
- No hedging about BNDRY's own platform limitations unless the customer needs to act on it (the no-automatic-trigger caveat is the one exception, since it changes what the customer's staff need to do).
- No restating the whole methodology back to them, only what was built and any real deviation from it.

## Verify every claim before sending

Band and "unrated" statements written from memory of the rules, instead of from what the rules return, are often wrong. Before the email goes out:

1. Turn each worked example into a fixture (an entity, and for windows, dates set relative to the day you test) and run it through Test Expression or `validateCelExpression`. The total in the email must be the one the engine returned, not your arithmetic. Then check the total against the tenant's actual rating levels to get the band.
2. Check every boundary sentence against the expression: `<=` includes the boundary day, a window is counted in hours (so 30 days is 720 hours, not "one month"), and a rating moves only when the entity is next evaluated.
3. Check every "this entity is not rated" or "defaults to" statement against the rule set at zero total: what band does an entity with no signals land on?
4. Re-read the email against the final rules, not the first draft of them. A rule that changed after the draft makes its example wrong.

## Worked example

> **Category 3: High risk**
> High risk fires when a high-value event is recorded, and holds for 30 days, resetting if another qualifying event happens in that window. Say someone triggers this on day 0. If nothing else happens, they drop back down on day 30. But if they have another qualifying event, or a review workspace gets created, on day 20, the clock resets from there and they stay High until day 50. This can continue indefinitely: as long as something happens at least once every 30 days it never lapses. The moment a full 30 days pass with nothing, it drops to whatever their remaining activity actually supports.
