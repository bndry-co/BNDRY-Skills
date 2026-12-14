# CEL documentation index

External references. Fetch directly when deeper detail is needed — don't rely on trained-in
knowledge of CEL semantics for anything load-bearing in a rule.

| Topic | URL |
|---|---|
| Overview / design rationale | https://cel.dev/ |
| CEL overview (deeper intro) | https://cel.dev/overview/cel-overview |
| Formal language spec — operators, macros, type system | https://github.com/cel-expr/cel-spec/blob/master/doc/langdef.md |
| cel-go Go API reference | https://pkg.go.dev/github.com/google/cel-go/cel |
| cel-go README (env options, examples) | https://github.com/google/cel-go/blob/master/README.md |

BNDRY runs cel-go. Test any version-specific behaviour from the cel-go documentation with Test Expression before relying on it.

## Core properties worth knowing before writing a rule

- **Non-Turing-complete** — no loops, no recursion, no unbounded computation. Every rule
  terminates. This is *why* it's safe to let CEL expressions live in tenant-editable config at
  all — there's no way to write one that hangs or DoSes evaluation.
- **Sandboxed** — an expression only sees what's bound to `this` (see
  [entity-evaluation-input-fields.md](entity-evaluation-input-fields.md)). No ambient access to
  anything else in the process.
- **Standard macros available in every rule**: `has(x)` (presence test — the correct tool for
  guarding oneof/optional access, see the field reference's oneof-guard section), `all()`,
  `exists()`, `exists_one()`, `map()`, `filter()`. Prefer `exists()`/`filter()` over a hardcoded
  `activityLogs[N]` index when scanning a variable-length list — an out-of-range literal index
  throws (recoverably, see main SKILL.md) where a macro simply returns `false`/an empty result.
- **Extensions enabled in BNDRY's environment:**
  the strings extension, version 2 (string helpers such as `contains` and `startsWith`, beyond the bare spec), the sets extension (set operations), and optional types (optional-chaining style operators; confirm the exact operator syntax against the cel-go README before relying on it).
- **Cost tracking is on**: every evaluation returns a cost figure, surfaced per rule as `cost` in the `RISK_RATING` activity log and in Test Expression. High cost on a rule is a signal to simplify
  it, not a hard limit BNDRY currently enforces.
