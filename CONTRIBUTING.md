# Contributing

Thanks for helping. This file is the shortest path from an idea to a merged
change.

## Before you report a problem

1. Check whether a similar issue already exists.
2. Confirm you run the latest commit or tag.
3. Prepare: Python version, MCP client, device and Android version, and steps.

Templates: [bug](.github/ISSUE_TEMPLATE/bug_report.md) and
[feature](.github/ISSUE_TEMPLATE/feature_request.md).

Report security problems privately — see [SECURITY.md](SECURITY.md).

## Changing code

```sh
uv sync --locked
uv run --locked python -m unittest discover
```

That is what CI runs, plus a `gitleaks` scan of the full history. A change is
ready when both pass and no new warnings appear.

- Fork → branch → pull request. One PR = one change.
- Keep the server read-only: it must never tap, scroll, or modify the app.
- New dependencies need a reason in the PR description.
- Do not commit capture archives with personal data, tokens, keys or
  `local.properties`-style secrets.
- Code and contributions are licensed under [MIT](LICENSE).

## Commit messages

- Short imperative title: `feat: expose screenshot size in summary`.
- No body when the title says enough; details belong in the code and the PR.
- One commit = one logical change, without build artifacts.

## Good practice

- Keep `viewowl_mcp.py` importable and testable without a device.
- Every new tool needs a unit test in `test_capture.py`.
- Errors returned to the model must be short and actionable.
- Remember Python 3.11 is the minimum supported version.
