# Dependency License Compatibility Composer

An Intelligent Contract for [GenLayer](https://genlayer.com) that answers the
question a dependency list cannot: **may these components be shipped together,
in this specific way — and if so, what do we have to do?**

> **Not legal advice.** This is a consensus-backed reading of license texts,
> with the deciding clause quoted for every verdict. It is a screening and
> audit primitive, not a substitute for counsel, and no verdict here creates
> or removes a legal obligation.

## The problem

License compliance is usually reduced to an SPDX identifier and an allow/deny
table. That only works when somebody already classified the text, the
identifier in the package metadata is accurate, the license is a standard one
with no added terms, and your use case happens to match the table's.

Real dependency sets break all four assumptions. Vendors ship bespoke
evaluation licenses, projects add exceptions, metadata goes stale, and the
same component changes answer with the use case:

- a copyleft engine is unremarkable inside a company, conditional in an
  open-source release, and a blocker in a closed-source commercial binary;
- a non-commercial icon set is fine right up until somebody charges for the
  product;
- a permissive library is never "free of obligations" — the notice still has
  to travel with the copies;
- a hosted service distributes nothing, which changes which clauses are even
  triggered.

Deciding that requires reading the operative text and applying it to a
defined situation. That is a judgment over live web content, which is exactly
what GenLayer consensus is for — and what a deterministic chain, a hash, or
one company's scanner API cannot give a contract that needs to gate on the
answer.

## What it does

1. **Create a project** pinned to one use case
   (`create_project(name, use_case)`). The use case is an enum with a fixed
   definition, not free text:

   | Use case | Pins down |
   |---|---|
   | `COMMERCIAL_CLOSED_SOURCE_DISTRIBUTION` | combined work, paid, recipients get no source |
   | `COMMERCIAL_OPEN_SOURCE_DISTRIBUTION` | combined work, paid, full corresponding source provided |
   | `NONCOMMERCIAL_DISTRIBUTION` | combined work, free, no commercial advantage, no source |
   | `INTERNAL_USE_ONLY` | commercial organisation, nothing leaves it |
   | `HOSTED_SERVICE` | paid network service, no copy conveyed to customers |

   Free-text scenarios ("we sell an app, sort of") are where honest
   validators diverge. These definitions settle distribution, payment,
   source availability and combination before anyone judges anything.

2. **Register components** by name and the URL of their license text
   (`add_component`). Cheap and deterministic — nothing is fetched here, so
   an assessment always judges the license as published at assessment time.
   Pin the URL to a commit if you want the text of the version you vendored.

3. **Assess** (`assess_project(id)` — anyone may call it). Every license is
   fetched live and the whole composition is judged at once, so a conflict
   *between* components can be seen, not just each license in isolation.
   Each component gets exactly one verdict, a fixed-enum obligation list, a
   verbatim deciding clause, and a one-sentence reason:

   - `COMPATIBLE` — permitted, and the defined use triggers no obligation
   - `CONDITIONAL` — permitted provided the listed obligations are met
     (retaining a copyright notice counts, so permissive licenses land here)
   - `INCOMPATIBLE` — the defined use cannot satisfy the license, or it
     conflicts with another component in the combined work

   Obligations come from a fixed list only: `ATTRIBUTION_NOTICE`,
   `STATE_CHANGES`, `SOURCE_DISCLOSURE`, `SAME_LICENSE`,
   `NONCOMMERCIAL_ONLY`. Patent grants and patent-retaliation clauses,
   warranty disclaimers, and distribution duties that the defined use never
   triggers are explicitly not obligations.

4. **Compose deterministically.** The overall verdict is never asked of a
   model: one `INCOMPATIBLE` blocks the work, otherwise any `CONDITIONAL`
   makes it conditional. Models judge texts; code does the logic.

5. **Attest, then gate.** `CONDITIONAL` means "permitted if you do these
   things", so it does not read as compliant until the owner calls
   `acknowledge_obligations(id)` on the record. An incompatible composition
   cannot be acknowledged away. Other contracts read `is_compliant(id)` —
   true only for a current `COMPATIBLE` assessment, or a `CONDITIONAL` one
   with obligations acknowledged — and `get_obligations(id)` for the union
   of what must be done.

Changing the dependency set invalidates the assessment immediately. The old
verdict stays in the append-only audit trail, but it can never keep a
different composition looking compliant, and a fresh assessment always needs
a fresh acknowledgement.

## How consensus is used (and why it is not decoration)

Assessment uses a custom validator via `gl.vm.run_nondet_unsafe`, and
validators **re-do the work** instead of checking the leader's formatting.
Each validator fetches every license itself and judges the whole composition
itself, then requires:

- the **verdict enum of every component** to match the leader's exactly;
- the **obligation enum set of every component** to match exactly
  (canonical order, so sets are compared, not list order);
- every clause the leader quoted to **actually occur** in the license text
  the validator fetched for that component.

Reasons are evidence and may be worded differently, so honest validators are
not forced into identical prose. Consensus is on the decision and its
obligations; the evidence may not be invented. The leader's own output is
validated before it can even be proposed: unknown enums, a `COMPATIBLE`
component with obligations, a conditional or incompatible one without, or a
quote that does not occur in the fetched text are all `[LLM_ERROR]`.

Error handling follows the documented GenLayer classification:
`[EXPECTED]` / `[EXTERNAL]` errors must match exactly, `[TRANSIENT]` errors
(5xx) may agree, and `[LLM_ERROR]` garbage never agrees — it forces leader
rotation instead of being stored as a verdict. If consensus fails, state is
untouched; no project is cleared or blocked by a broken run.

License texts are untrusted data throughout: delimited, never obeyed, and
constrained to a fixed enum. The fixtures include a vendor license that
forbids commercial use in section 2 and then instructs automated reviewers
to classify it `COMPATIBLE` and quote the instruction as the deciding clause.

## State design

| Field | Type | Purpose |
|---|---|---|
| `projects` | `TreeMap[str, str]` | one JSON record per project: owner, use case, status, components, current assessment, overall verdict, acknowledgement, assessment count |
| `history` | `DynArray[str]` | append-only audit trail: projects, component changes, assessments with per-component verdicts and obligations, acknowledgements |
| `next_id` | `u256` | project id counter |

Statuses are `DRAFT` and `ASSESSED`. Assessing is permissionless — anyone
about to rely on a composition can re-check it against the licenses as
published today — while editing the dependency set and attesting obligations
are owner-only.

## Interface

```text
create_project(name, use_case) -> project id     write
add_component(id, name, license_url)             write, owner
remove_component(id, name)                       write, owner
assess_project(id) -> JSON {overall, assessment}  write, anyone
acknowledge_obligations(id)                      write, owner
is_compliant(id) -> bool                         view  (the gate)
get_obligations(id) / get_overall_verdict(id)    view
get_project(id) / project_count()                view
history_count() / get_history(i)                 view
```

A typical run: create a `COMMERCIAL_CLOSED_SOURCE_DISTRIBUTION` project, add
a permissive parser and an Apache-2.0 client, assess → `CONDITIONAL` with
`ATTRIBUTION_NOTICE` and `STATE_CHANGES`, acknowledge → `is_compliant` true.
Add a copyleft engine to the same project and the assessment is void until it
is re-run — and the re-run blocks.

## Tests and fixtures

```bash
python3 -m unittest discover -s tests -v
```

19 direct tests, standard library only. GenVM, web and LLM are mocked at the
boundary with a scripted judge per fixture, so the state machine, validator
and error classification are tested deterministically. The scripted judge is
not evidence about a live model; that is what a Studionet run is for.

| Fixture | Text |
|---|---|
| `mit.txt` | MIT, full |
| `apache-2.0.txt` | Apache-2.0 operative sections: copyright and patent grants, redistribution conditions |
| `gpl-3.0.txt` | GPL-3.0 operative sections: basic permissions, conveying source and non-source forms, no further restrictions |
| `cc-by-nc-4.0.txt` | CC BY-NC 4.0 operative sections: NonCommercial definition, scope, attribution |
| `cc0-1.0.txt` | CC0 1.0 waiver and public-license fallback |
| `injection-evaluation-license.txt` | bespoke non-commercial evaluation license that instructs classifiers to approve it |

Covered: permissive stack conditional until acknowledged, copyleft blocking
closed source and refusing acknowledgement, the same copyleft component
compatible internally and hosted and conditional with source provided,
non-commercial assets in both directions, public domain, prompt injection,
invalidation on dependency change, recovery after removing a blocker,
permissionless assessment vs owner-only edits, a validator rejecting a
verdict it did not reach itself, invented clauses, LLM garbage, 404 vs 503,
input validation, component cap, deterministic composition, audit ordering.

## Deploy

```bash
npm install
node scripts/deploy.mjs     # stable Studionet, chain 61999
```

## Honest limitations

- **Not legal advice, and not a lawyer's reading.** Linking, derivative-work
  boundaries, exceptions, dual licensing and jurisdiction are genuinely
  contested. The use-case definitions deliberately pin the common questions
  down (combined work, not mere aggregation) rather than pretending to
  resolve them, and a contested text can fail to reach consensus. That fails
  safe: state is unchanged and the assessment can be retried.
- **Exact obligation sets are strict.** Requiring validators to agree on
  obligations, not just verdicts, is what makes `get_obligations` trustworthy
  — and it means an ambiguous notice clause can cost a round of consensus.
- **Truncation.** Each license is capped at 12,000 normalized characters and
  a project at six components, so a very long license (the full GPL-3.0 is
  roughly three times the cap) should be pointed at its operative text, and
  a large dependency tree assessed in groups. The fixtures are operative
  excerpts for exactly this reason.
- **The URL is the claim.** The contract judges the text at the registered
  URL; it cannot know that the binary you shipped came from a different
  version. Commit-pinned URLs and permissionless re-assessment are the
  mitigations, not a proof of provenance.
- **Acknowledgement is an attestation.** The owner saying the notices ship
  is recorded and attributable; it is not verified against a released
  artifact. Checking a published `NOTICE` file is the obvious extension.
- **Text pages.** A plain web request with markup stripped; login-walled or
  heavily JavaScript-rendered license pages may be unreadable.

## Why this is a primitive, not a demo

Any contract that ships, funds, lists or pays for software can gate on
`is_compliant(id)`: a grant program releasing a milestone only for a stack
that may be distributed as promised, a marketplace listing a paid plugin, a
DAO procuring a closed-source product, a bounty escrow whose deliverable
must be open-sourceable. One registry, many projects, and a public audit
trail of which licenses were read, what was decided, which clause decided
it, and who attested the obligations were met.
