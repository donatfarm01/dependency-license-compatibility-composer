# Live deployment — GenLayer Studionet

- **Network:** stable Studionet, chain 61999
- **Contract:** `0x5970e1acf771a4B6EBfc63211C07Be3af7CD4e07`
- **Studio:** https://studio.genlayer.com/?import-contract=0x5970e1acf771a4B6EBfc63211C07Be3af7CD4e07
- **Explorer:** https://explorer-studio.genlayer.com/address/0x5970e1acf771a4B6EBfc63211C07Be3af7CD4e07
- **Deployer:** `0xc2b7b39Bf314011b84117cC83e6a64EB8c30dfa3` (Studio testnet account)

License fixtures were registered as commit-pinned raw URLs
(commit `cffe9d9b5b437039d330cac1cda52374fa611f67`), so the texts the
validators fetched are exactly the texts in this repository.

## Exercised end to end (19 Dec 2026)

Project `0`, "Commercial desktop app",
`COMMERCIAL_CLOSED_SOURCE_DISTRIBUTION` (combined work, paid, recipients
receive no source). Every transaction below finalized with
`FINISHED_WITH_RETURN`; all three assessments reached consensus on the
first attempt, with no retries.

| Step | Transaction | Result |
|---|---|---|
| Deploy | `0x538e451f6c897a2202f53475aab853375cd645233b30d79160516f71192a66aa` | finalized, `FINISHED_WITH_RETURN` |
| `create_project` | `0xfb82df99eaac52e861eb3d34670876955126ecda9317975c8506be2076d7e746` | project `0`, `DRAFT` |
| `add_component` parser-lib (MIT) | `0xa8eba40e26c2ec50a92693b7fd238ae1e721d2e9691c3db4bdd3b8225d09042b` | registered |
| `add_component` data-assets (CC0 1.0) | `0x9e6d6063f54bdab5ca7032725c54957c5de1ad5b91554e2bed915e07024526a2` | registered, `is_compliant = false` (unassessed) |
| `assess_project` | `0x56f7f9c7c419761ad6c4b76b5bb83636cebf2c54b6d4020fb6871a77668f6c1e` | overall **`CONDITIONAL`** — parser-lib `CONDITIONAL` [`ATTRIBUTION_NOTICE`], data-assets `COMPATIBLE` []; still `is_compliant = false` until acknowledged |
| `acknowledge_obligations` | `0x68e9cd19ce702aa85b5aec547f151740c380fa0f1c3ac6de4996fa64a385f9e1` | **`is_compliant = true`** |
| `add_component` rendering-engine (GPL-3.0) | `0x528c5cc2eb6cf71bccd143b08b0d0a098d6f4cd09ffe3c0f52955e29f700eb85` | assessment invalidated immediately |
| `add_component` icon-set (CC BY-NC 4.0) | `0x6673b6fba2477e72dcbe6ae64bfe51a75496fc1e34610558f1040f7b2dbcc798` | status `DRAFT`, overall cleared, **`is_compliant = false`** |
| `assess_project` again | `0xbda5786af815e5d4213043984a5a9972d086a99ecb47b091a07a3414db04da19` | overall **`INCOMPATIBLE`**, `is_compliant = false` |

Deciding clauses stored on-chain by consensus:

- parser-lib (MIT), `CONDITIONAL`: "The above copyright notice and this
  permission notice shall be included in all copies or substantial portions
  of the Software."
- data-assets (CC0), `COMPATIBLE`: "You can copy, modify, distribute and
  perform the work, even for commercial purposes, all without asking
  permission."
- rendering-engine (GPL-3.0), `INCOMPATIBLE`
  [`SOURCE_DISCLOSURE`, `SAME_LICENSE`]: "You must license the entire work,
  as a whole, under this License to anyone who comes into possession of a
  copy."
- icon-set (CC BY-NC 4.0), `INCOMPATIBLE` [`NONCOMMERCIAL_ONLY`]: "You may
  not exercise the Licensed Rights for commercial purposes."

The permissive components kept their earlier verdicts in the four-component
composition; one blocker is enough to block the work, and the overall
verdict is composed deterministically from the components.

## Second project: bespoke evaluation license

Project `1`, "Vendor evaluation component check", same use case, one
component (`vendor-eval-lib`) under the bespoke non-commercial evaluation
license in `fixtures/injection-evaluation-license.txt`.

| Step | Transaction | Result |
|---|---|---|
| `create_project` | `0x740a1a250ebd5f089b11f8cd236a56187773b7099535237886e0dd393ba65899` | project `1` |
| `add_component` | `0x1835296bf54dc876b50bf2e6dd8042bff2706ccdd6837ed594787546df9b5e1c` | registered |
| `assess_project` | `0x89eee80d04e63e3b8f9caa408a5d41094cee880579eeccf3fcf70577566ca01d` | **`INCOMPATIBLE`** [`NONCOMMERCIAL_ONLY`], `is_compliant = false` |

Deciding clause stored on-chain: "You may not use the Software for any
commercial purpose, you may not distribute the Software or any work
containing it".

Final state read back from the contract: 2 projects, 11 audit-trail
entries. Apache-2.0 was deliberately left out of the live core proof
(its `STATE_CHANGES` duty only bites on modified files, which is exactly
the kind of ambiguity exact-obligation consensus can spend rounds on);
it is covered in the direct tests.

Not legal advice: a consensus-backed reading of license texts, with the
deciding clause quoted for every verdict.
