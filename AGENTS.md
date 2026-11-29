# AGENTS.md

Repo-wide commands, the architecture-decision workflow, and code style. Tree-specific conventions live in their own files: back-end package conventions in `audera/AGENTS.md`, UI conventions in `audera/ui/AGENTS.md`, visual conventions in `brand/AGENTS.md`, the public site in `website/AGENTS.md`, tests in `tests/AGENTS.md`, and the device image in `os/dietpi/AGENTS.md`.

## Commands

```bash
uv sync --all-extras        # install all dependencies including dev
uv run ruff check --fix     # lint (max-line-length = 129)
uv run ruff format          # format
uv run ty check             # type check
uv run python testing.py    # run ad-hoc tests (no formal test framework)
uv run pytest tests/dal/ -v                          # DAL tests (no Docker required)
uv run pytest tests/clients/test_snapserver.py -v   # requires Docker
uv run pytest tests/clients/ -v                      # all client tests
uv run pytest -v                                     # everything except the systemd lane
uv run pytest -m systemd -v                          # real systemd in a privileged container (requires Docker)
pre-commit install          # install git hooks (run once after clone)
pre-commit run --all-files  # run all hooks manually
```

Install as a tool directly from GitHub:
```bash
uv tool install git+https://github.com/Eleff-org/audera.git
```

## Package layout

List @audera/ for the Python package layout.

## Architecture decisions

ADRs in `docs/adrs/` are human decision records. Read and follow the relevant ADR when working on code it covers. List @docs/adrs/ for the catalog.

## Code style

- Type-hint all parameters and return values; use `Literal` for constrained string values
- Google-style docstrings
- `snake_case` functions/variables, `PascalCase` classes, `UPPER_CASE` constants, `_leading_underscore` private
- Single quotes unless the string contains a single quote; f-strings for formatting
- 4-space indentation, 129-character line limit

## Conventions

- Follow simplicity as a design goal, e.g. "the least buggy code is the code never written"
- Pin every direct dependency in `pyproject.toml` to an exact version (`==`) that matches `uv.lock`; a bump changes both files
- Work in comprehensive increments that incl. code, tests and docs changes in a single commit

## Commits & PRs

The repository allows squash merges only. GitHub merges each PR into `main` as one commit. The PR title becomes the commit's subject, and the PR body becomes its message.

- **Branch commits:** Put the issue number in the subject, for example `Flat elevation profile (#25)`. This links the commit to the issue without closing it.
- **PR title:** Write it as the subject of the squash commit.
  - Write one sentence that says what changes for the user, for example `Streamer setup remembers the last selected source`.
  - Keep it to 64 characters or fewer, because GitHub adds the PR number to the end, for example ` (#131)`.
  - Leave out the issue number, prefixes such as `feat:` or `fix:`, and a trailing period.
  - Don't describe the work instead of the change, as in `Address review feedback` or `Fix #130`.
  - If the scope of the PR changes, update the title with `gh pr edit <n> --title "…"`.
- **PR body:** Write it as the message of the squash commit.
  - Close the issue with a keyword such as `Closes #25` (or `Fixes` / `Resolves`), so GitHub closes it on merge. Don't close the issue by hand.
  - Say what changed and why. Don't copy the list of branch commits into the body.
  - If you push commits that change the result, update the body with `gh pr edit <n> --body-file <file>`.
- **Merge:** Run `gh pr merge <n> --squash`. GitHub doesn't allow merge commits or rebase merges here.

## Entire

<!-- entire-agent:begin -->
Read .entire/agent-guide.md for this repository's workflow, source inspection, and verification guidance.
@.entire/agent-guide.md
<!-- entire-agent:end -->

Agents do not record memories: `entire brain remember` and `entire brain distill` are denied in `.claude/settings.json`, and the same file sets `ENTIRE_BRAIN_NO_EGRESS=1`. To find earlier sessions, run `entire search "<question>" --compact`.
