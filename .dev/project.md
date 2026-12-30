# Project Context

## Overview

QuietNook is a mobile focus and reading companion. A reader chooses one of three places (Rainy Porch / Hiên mưa, Morning Café / Cà phê sáng, Midnight Library / Thư viện đêm), tunes five sounds and lets a focus interval pass into open-ended overtime before choosing a break. It ships in Vietnamese and English.

**Current state: documentation and team setup only.** The repository holds the H2.3 product, design, architecture, data and delivery documents plus the team setup. It contains no application code, package manifest, lockfile, build command or test command yet. The technology stack is undecided. See [README.md](../README.md) for the document map and [docs/context.md](../docs/context.md) D8 for what work the Owner has allowed.

## Tech Stack

The stack is undecided. Nothing is installed in this repository.

### Languages
- Present today: Markdown documents only.
- Candidates, not decisions: see [TECHSTACK.md](../TECHSTACK.md). The Owner chooses the stack after the M0 result.

### Frameworks
- None yet. M0 compares candidates on physical Android devices ([docs/delivery.md](../docs/delivery.md)).

### Testing
- None yet. Acceptance criteria QN-01 to QN-19 are in [docs/spec.md](../docs/spec.md); the independent acceptance procedure is in [docs/delivery.md](../docs/delivery.md).

### Build Tools
- None yet. Versions and tooling are pinned before M0 once the stack candidates are agreed.

## Key Directories

| Directory | Purpose |
|-----------|---------|
| `docs/` | PRD, research and decisions, assets and rights, acceptance spec, roadmap and delivery checks |
| `.orpus/` | Orpus merge gate configuration (`config.toml`) and the team files from `orpus team init`: role briefs and the lead brief in `team/`, the process contract, criteria standard and handoff in `protocol/`, and PR, brief and criteria templates in `templates/` |
| `.github/scripts/` | Repository checks, such as the relative link check |
| `.github/pr-naming/` | Vendored PR naming validator (dev-workflow) |
| `.dev/` | dev-workflow specs, changes and archive |

## Architecture

No code exists yet. The planned runtime is described in [ARCHITECTURE.md](../ARCHITECTURE.md) and [DATA_MODEL.md](../DATA_MODEL.md): one serialized native session owner advances time and accepts settings, the UI renders immutable snapshots and sends typed intents, and audio, clock, preferences and lifecycle sit behind adapters. These are proposals until the Owner decides.

Run `/dev-workflow:init` with "Deep" analysis once application code exists to populate this section.

## Conventions

### Naming
- Keep AC identifiers stable across revisions. Retire obsolete IDs explicitly.
- Use QuietNook for visible and accessible branding in both locales.

### Code Style
- No code, linter or formatter configuration yet.

### Testing
- No test suite exists yet. When reporting, state untested behavior explicitly. Demo and simulated clocks cannot certify timing criteria.

### Git
- The naming standard is in `.github/pr-naming/README.md`. Before branching, committing and submitting, run `node .github/pr-naming/standard.cjs check --branch '<branch>' --title '<title>'`. The PR naming GitHub Actions workflow checks the branch and title on each pull request.
- This repository is public. Never commit personal paths, email addresses, credentials, session IDs, private evaluation data or personal captures.
- Keep the historical HTML and its images out of the repository. Add other media only with a rights record in [docs/assets.md](../docs/assets.md) that clears it for public redistribution.
- Orpus is the merge gate (`.orpus/config.toml`). Changes to `.dev/config.yaml`, `docs/spec.md`, `docs/prd.md`, `docs/context.md`, `docs/delivery.md`, `docs/assets.md` and `TECHSTACK.md` need owner review.
- The team roles (dev, tester, reviewer, lead) and what the Orpus hook denies each of them are summarized in AGENTS.md. The gates every role runs are in [.orpus/protocol/process-contract.md](../.orpus/protocol/process-contract.md).
- `approval_guard` in `.dev/config.yaml` is `lead-delegation`: a team-ops lead may set a proposal's Status to approved under `.team/delegation.md`, and each approval is audited. Only the owner changes this setting.

## Build Commands

There are no app build, format, lint or test commands yet. The change that adds the app adds them here and in the process contract. These are the gates that run today:

| Command | Purpose |
|---------|---------|
| `node .github/pr-naming/standard.cjs test` | Self-test the vendored naming validator |
| `node .github/pr-naming/standard.cjs check --branch '<branch>' --title '<title>'` | Check the branch with the PR title and with each commit subject |
| `(cd .github/pr-naming && shasum -a 256 -c SHA256SUMS)` | Verify the vendored validator files |
| `node "<dev-workflow plugin dir>/scripts/dev-spec.js" validate` | Validate dev-workflow specs |
| `node .github/scripts/check-links.cjs` | Check that every relative Markdown link resolves |

## Notes

- Engineering prose is in English. Review both UI locales (Vietnamese and English) together.
- Owner decisions are recorded in [docs/context.md](../docs/context.md). D8 allows work to start on the team setup and the M0 feasibility trial; M1 and later need the M0 result and a stack decision by the Owner, and release, publication, distribution and spending each need a separate Owner decision.
