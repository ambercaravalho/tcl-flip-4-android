## Summary

<!-- What changes and why. -->

Fixes #

## Testing

<!-- Commands run and results, for example `python3 -m unittest discover -s tooling/tests`. -->

## Device impact

- [ ] No device action was needed.
- [ ] Device work was done and is recorded in `docs/findings/`: <!-- link -->
  - [ ] EDL reads used `--skipresponse`; writes did not.
  - [ ] Every write was read back and compared before reboot.
  - [ ] Root/debug state was verified after each boot.

## Checklist

- [ ] The linked issue is updated with the outcome.
- [ ] `CHANGELOG.md` `[Unreleased]` is updated, or the change is not user-visible.
- [ ] Docs are updated, or no docs change is needed.
- [ ] No backups, images, logs or device identifiers are committed.
