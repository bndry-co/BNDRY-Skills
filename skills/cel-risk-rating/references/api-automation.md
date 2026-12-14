# Automating risk rating checks through the API

Public endpoints only, for checking a rule set against real entities: evaluate an entity, read its evaluation input, test an expression, and record the activity a rule reads. The paths are REST mappings from BNDRY's API reference; confirm them there before scripting, because the API is `v1alpha`.

| Purpose | Request |
|---|---|
| Evaluate one entity (stores the rating and writes a `RISK_RATING` log) | `POST /v1alpha/entities/{id}:evaluate` with body `{}` |
| Read the input a rule would see | `GET /v1alpha/entities/{id}:evaluationInput` (newest 50 logs only; real evaluation uses 1,000) |
| Compile, and optionally evaluate, one expression | `POST /v1alpha/tenants/current:validateCelExpression` with `{"expression": "...", "evaluationInput": {...}}` |
| Find a tenant's activity types | `GET /v1alpha/activityLogTypes?filter=<label>` (fuzzy match on the label; the `name` is what a rule compares) |
| Record a custom activity | `POST /v1alpha/activityLogs` (the body is the activity log) |
| Find an entity | `GET /v1alpha/entities?filter=<text>` (fuzzy match on display name only) |
| Update an entity | `PATCH /v1alpha/entities/{id}` with an `update_mask` |

## Rules of use

- **Evaluation writes.** `:evaluate` changes the entity's stored rating and adds a log. Use `validateCelExpression` for read-only checks; the in-app Test Expression never writes a rating either.
- **Pass criterion for a live evaluation.** The response's `activityLog.payload.bndryRiskRatingResult.rules` lists as many rules as are enabled and every enabled rule has `success: true`. A 200 with no rules run, or with failed rules hiding as zeros in the total, is not a pass. Compare the entity's rating before and after at identical inputs, because the stored rating changes only when an evaluation runs.
- **Custom activities need their type first.** Look up or create the activity type, then log against its resource `name` (`activityLogTypes/...`), never the label. There is no amount field; record one type per band if a rule must tell amounts apart. Set the activity time deliberately: it becomes `occurredTime`, which time-window rules read.
- **Updates apply the fields you name.** With an `update_mask`, only those fields change; without one, every populated field is applied. Read the entity back afterwards, because a 200 only means the request was accepted.
- **Entity lookup is by display name only.** There is no server-side filter on annotations or custom fields: list and filter client-side, or work from an export.

## Things to watch

- Tenant settings calls accept only `tenants/current`; another tenant name gave a 400 or a silent no-op.
- Test fixtures change what a rule sees. Delete or back up anything you create, and record the tenant's rating levels before changing them so you can restore them exactly.
