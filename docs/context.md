# QuietNook research and decisions

Record date 2026-12-29. Dates mark handoff review unless explicitly stated.

| ID | Status and source | Decision and consequence |
|---|---|---|
| D1 | Approved, Owner brief | The prototype sets the intended experience, hierarchy and interactions. D7 governs production media. |
| D2 | Approved 2026-12-29, Owner update via coordinator | QuietNook supersedes the temporary wordmark and pending name in both locales. Narrow header choice remains open between icon only, second row and smaller lettering. Compare 360 and 412 dp in both locales. Tagline, store subtitle, identifiers and publication remain open. |
| D3 | Observed, snapshot source review | Defaults, gain curves, continuing pause ambience and quick restart describe this revision. Browser persistence errors can be silent. Capture those distinctions before agreeing native behavior. |
| D4 | Recommended, engineering review | Test Android first with a native audio owner and shared UI candidate. Early route and background measurements can reverse the choice. See [trade-offs](../TECHSTACK.md). |
| D5 | Proposed, product risk review | Keep time independent of output. Supersede H2 cold reset. Recover same-boot time silently after process loss. Require explicit audio recovery after route loss or death. See [interruption proposal](../ARCHITECTURE.md). Confirm with Owner before hardening. |
| D6 | Open, release review | Decide normal screen timeout versus keep-awake, optional vibration or notification for silent goals (check permission and denial separately), route tolerance, transient resume, media keys, lock privacy, synthesis versus rendered loops, and public demo visibility, background duration and controls, paused and completed listening, restore policy, acceptable resource budgets, device coverage, art rights and audio sign-off. See [gates](delivery.md). |
| D7 | Owner decision, H2.3 | The next implementation session will research, select, combine and validate visuals and audio together. Keep the three places, five controls per room, time behavior and reading experience. Artwork, recordings, synthesis, files, combinations, layer identities, defaults and effect recipes are open. Prototype values are examples only. No licenses, pipeline or stack are approved. |
| D8 | Owner decision, 2026-12-30 | Work may start in this repository, beginning with the team setup. Whether this covers the M0 trial is open and needs Owner confirmation before any M0 code. M1 and later need the M0 result and a stack decision by the Owner. Merging this row also retires the documentation-only scope, the Markdown-only inventory and the SHA256SUMS manifest of H2.3. No release, publication, distribution or spending authority. |

## Evidence and limits

Inspection of the separately held HTML establishes control flow and embedded resources. No fresh browser, device or listening results.

H2.1 review on 2026-12-29 corrected P4 from the HTML non-break condition, separated milestone evidence and recorded embedded metadata. Stack candidates came from team discussion, without Owner approval. iOS remains proposed. Keep evidence per device and step and separate observation gaps from product failures.

H2.2 adds [reproducible porch image provenance](assets.md). Rights and distribution decisions remain open.
