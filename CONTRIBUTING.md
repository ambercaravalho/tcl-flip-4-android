# Contributing

Thank you for helping. This project flashes phones over Qualcomm EDL, where a bad write can permanently brick a device, so evidence and recoverability come before speed.

## Reporting

- **Install or usage report:** use the device report form. Reports from more T440W phones are the most useful contribution right now.
- **Bug or feature request:** use the matching issue form.
- Never attach eMMC backups, partition dumps, serials, IMEI numbers, or logs that contain them. See [SECURITY.md](SECURITY.md).

## Workflow

1. Find or open an issue before starting work. If you find another problem along the way, open a separate issue instead of widening the current one.
2. Create a branch named `<type>/<issue>-<slug>`, for example `fix/2-check-slot-before-download`.
3. Open a pull request that says `Fixes #N` or `Refs #N`. `main` accepts only pull requests with passing CI and is squash-merged, so the pull request title becomes the commit message.
4. Keep the issue updated with decisions, negative results and scope changes.
5. Record user-visible changes under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md).

## Device work

The rules in [AGENTS.md](AGENTS.md) apply to human contributors too. In particular:

- Record each device session in `docs/findings/`, starting from [the session template](docs/findings/SESSION_TEMPLATE.md), and link it from the issue.
- EDL reads use `--skipresponse`; writes never do.
- Write both vbmeta partitions by raw verified LBA, never by name.
- Read back and compare every write before rebooting.
- Keep a verified full backup of the same phone before any write.

Issues that need device writes or experiments carry the `device-risk` label.

## Tests

The unit tests use only the Python standard library:

```bash
python3 -m unittest discover -s tooling/tests
```

CI runs them on Linux with the current Python and Python 3.11, along with `bash -n` on the shell scripts, once per pull request. To keep Actions usage low, CodeQL runs only when a release is published, monthly, and on demand: for a security-relevant change, start the CodeQL workflow by hand from the Actions tab (or `gh workflow run codeql.yml --ref <branch>`).

## Repository layout

- `docs/guides/`: end-user instructions.
- `docs/reference/`: durable facts about the device and release.
- `docs/runbooks/`: procedures.
- `docs/findings/`: one record per research or device session. Completed findings are historical; correct them with a dated addendum or a later session.
- `tooling/`: scripts, tests and release manifests.
- `artifacts/` and `evidence/`: local, ignored outputs. Never commit backups, images, captures or logs.

## Releases

See the release policy in [Build and verify the release](docs/runbooks/build-and-release.md). Tags are never moved or deleted, and corrections ship as a new patch release.
