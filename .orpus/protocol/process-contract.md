# Process contract

Rules every role of this repository follows. Edit them for this repository; they are owner-review.

## Gates

A dev runs every gate below on the head it reports, and lists each command with its result in the `[PR ready]` message. The tester and the reviewer run them again on the same head.

- Naming: `node .github/pr-naming/standard.cjs test`, then `node .github/pr-naming/standard.cjs check --branch '<branch>' --title '<PR title>'`, and the same check with `--title` set to each commit subject.
- Vendored validator: `(cd .github/pr-naming && shasum -a 256 -c SHA256SUMS)` reports every file OK.
- Specs: `node "<dev-workflow plugin dir>/scripts/dev-spec.js" validate`, run from the repository root, exits 0.
- Relative links: `node .github/scripts/check-links.cjs`, run from the repository root, exits 0.
- Probe core, probe-only: `cd probe && ./gradlew :core:test`, run from the repository root on JDK 17, exits 0 with no test skipped, failed or errored. It applies to changes under `probe/` and tests the M0 probe signal core only; it does not choose the product stack.
- Probe engine and app, probe-only: `cd probe && ./gradlew :engine:testDebugUnitTest :engine:assembleRelease :app:assembleRelease`, run from the repository root on JDK 17 with the Android SDK (platform 37.0, build tools 37.0.0), exits 0 with no test skipped, failed or errored. It applies to changes under `probe/` and builds the M0 probe's Android engine and probe app only; it does not choose the product stack.

The repository has no application code yet, so it has no app build, format, lint or test gate. The only code is the M0 probe under `probe/` (the signal core, the Android engine and the probe app), with the probe-only gates above; the product stack stays undecided. The change that adds the app adds its commands here and in `.dev/project.md`.

A gate that cannot run (a broken environment, a busy machine) is reported as not run, with the reason. It is never reported as passed.

## Effort

`orpus team start-cmd` picks each session's model and effort from the table of ADR-0014 rule 6, by role and impact tier, and prints the tier and the reason. Raise a tier only for a written reason; never lower the one the changed paths give.

## Dispatch

- One task, one PR, one branch.
- Each PR has three sessions: a dev, a tester and a reviewer. No session holds two of these roles on one PR.
- The lead starts each session with the lines `orpus team start-cmd` prints, and registers it with the `orpus role set` line printed last.
- A session reads its persona first: `orpus team brief <role>`.
- Only the lead merges, with `orpus merge`, under a grant; owner-review PRs are merged by the owner, unless a grant given with `--owner-review` covers them.
