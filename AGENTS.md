# Agent operating rules

This repository supports installing, recovering and rebuilding Android 14 on the TCL Flip 4 5G (T440W). Evidence and recoverability take priority over completing a device experiment.

## Required reading

Before proposing device actions, read:

1. [the docs index and bring-up summary](docs/README.md)
2. the latest relevant finding (including the pinned archive linked there)
3. the applicable page in `docs/reference/`
4. the applicable procedure in `docs/runbooks/`

Use the tracked release manifest for shipped hashes and ranges; session input hashes and intermediate read-backs are not release identities.

## Session discipline

- Use one `docs/findings/YYYY-MM-DD-NN-slug.md` file per research/device session, based on `docs/findings/SESSION_TEMPLATE.md`.
- Record starting state before changing anything: mode, slot, fingerprints, exact flashed hashes, backup state, ADB/root state, and current symptom.
- Change one experimental variable at a time.
- Separate direct observation, inference, and unverified hypothesis.
- Record negative results and process mistakes; do not silently remove them.
- Completed findings are historical. Correct them with a dated addendum or a linked later session, not a rewrite that erases the original conclusion.
- End with exact device state, modified sectors/partitions, rollback path, and the smallest safe next step.

## Non-negotiable device gates

- Confirm the user's current device mode and outcome between risky or state-changing steps.
- Never infer root/debug state from image contents. After each boot verify `ro.debuggable`, `ro.force.debuggable`, `service.adb.root`, `adb shell id`, `adb root`, and the permissions needed by the planned diagnostic.
- EDL reads use `--skipresponse`; writes never do.
- Never trust EDL success text. Read back and compare every write before reboot.
- Use raw verified LBAs for both vbmeta partitions; name-based writes have falsely reported success.
- Confirm target slot, GPT geometry, source hashes, pre-write backups, and rollback commands before writing.
- Region A was overwritten during Lineage testing. Do not claim metadata-only stock rollback is sufficient.
- Stop and document contradictory evidence instead of forcing the next step.

## Repository hygiene

- Preserve unrelated working-tree changes and ignored/private artifacts.
- Keep durable facts in `docs/reference/`, procedures in `docs/runbooks/`, and outcomes in `docs/findings/`.
- Use paths under `artifacts/`, `evidence/`, and `tooling/`; do not recreate the former root-level directories.
- Check prior disproven assumptions before repeating a display experiment.
- Distinguish the shipped display pair from experimental controls. See the [SPI evidence and trace gate](docs/reference/spi-display-path.md) before proposing another driver variant.

## Writing

- Never hard-wrap prose at 80 columns or any other width. Write each paragraph and each list item on a single line, in Markdown files, release notes, issue and pull request bodies, and comments. GitHub renders single newlines in release notes, issues and comments as visible line breaks.
- Put newlines only between paragraphs, list items, headings, table rows and lines of code.

## GitHub issues and pull requests

All work is tracked in GitHub issues on `ambercaravalho/tcl-flip-4-android`. Pass `-R ambercaravalho/tcl-flip-4-android` to every `gh` command; the `upstream` remote is the retired `tcl-flip-4-root` repository.

- Find or open the issue before starting work. File newly discovered deficits as new issues instead of widening the current scope, and link them from the pinned usability roadmap issue.
- Never push to `main`. Work on a branch named `<type>/<issue>-<slug>` and open a pull request that says `Fixes #N` or `Refs #N`. `main` requires a pull request with passing CI and accepts squash merges only.
- Update the issue as work progresses: decisions, the findings file for each device session, negative results, and scope changes.
- Close an issue only through a merged pull request or with a comment that gives the verification evidence. Close as not planned only with a stated reason. Leave unfinished issues open with their current status.
- Label issues that need device writes or experiments `device-risk`; the device gates above apply to them.
- Record user-visible changes under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md) in the same pull request.
- Never move or delete release tags. Corrections ship as a new patch release; see the release policy in [Build and verify the release](docs/runbooks/build-and-release.md).

See [CONTRIBUTING.md](CONTRIBUTING.md) for the contributor workflow.
