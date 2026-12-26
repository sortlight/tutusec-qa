# Contributing

1. Open an issue first for anything larger than a small fix.
2. Work on a branch and keep one topic in each pull request.
3. Run the tests in the [README](README.md#testing). Add a test for a changed behaviour.
4. Describe what you tested and what you could not.

By contributing, you agree that your work is released under the [Apache License 2.0](LICENSE).

## Rules

- Never commit `.env`, tokens, databases, logs, reports or files uploaded by a user. The only exception is `samples/demo-shop/.env`, whose values are made up.
- Never show an invented finding or claim that a scan ran when it did not.
- Do not weaken upload checks, isolation or target verification to make a test pass.
- Try scanners only on `samples/`, the practice site or applications you own.

## Dependencies

Edit the `.in` files, then regenerate the locked `.txt` files with [uv](https://docs.astral.sh/uv/). For example, in `backend/`:

```bash
uv pip compile requirements.in --universal --python-version 3.12 --generate-hashes --no-header -o requirements.txt
```

Do the same for `requirements-scanners.in`, `requirements-dev.in` and `runner/requirements.in`.

## Releases

1. Change the version in `frontend/package.json` and `backend/tutusec/__init__.py`, and add an entry to `CHANGELOG.md`.
2. Run every test, including end to end.
3. Tag the commit, for example `v1.1.0`, and create a GitHub release from the tag. Attach a `dist.zip` built from it.

To add a scanner, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#add-an-engine).
