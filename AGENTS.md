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

## Code organization

The `audera` package sits in four layers. A module uses its own layer and the layers below it, never a layer above.

1. **Front-ends:** `cli/` and `ui/`.
2. **Domains:** `domains/` (DSP, sources).
3. **Boundaries:** `clients/` (Snapserver, CamillaDSP, PlexAmp), `services/` (host side effects), `dal/` (stored state).
4. **Leaves:** `models/`, `errors.py`, `io.py`, `settings.py`.

- **One rule, one place.** A rule that the CLI and the UI both follow is one function in the domain that owns the state, and both call it. A derived condition is one function, never an inline copy.
- **State behind its owner.** New state is a field on the model or the DAL that owns it, read and changed through that module's functions.
- **Kinds are `Literal` or `Enum`.** A new kind or mode is a value, not a `bool`.
- **Small units.** A function does one step. A function past about 80 lines, or a module past about 1,000, splits along a seam the code already has.
- **Smallest surface.** A name that only its module uses starts with `_`.
- **No abstraction ahead of the second caller.**

## Conventions

- Follow simplicity as a design goal, e.g. "the least buggy code is the code never written"
- Pin every direct dependency in `pyproject.toml` to an exact version (`==`) that matches `uv.lock`; a bump changes both files

## Where knowledge goes

A fact goes in the first place that can hold it:

1. The code: a type, a name, a docstring.
2. A test.
3. This `AGENTS.md`.
4. A tree `AGENTS.md` (`audera/`, `audera/ui/`, `tests/`, `brand/`, `website/`, `os/dietpi/`), or an ADR for a decision.

**Document each fact in one place.** Elsewhere, link to that place. CLI commands and flags: `docs/dev/CLI.md`. Device setup: `docs/getting-started.md`. Web app features: `docs/features.md`. Local development: `docs/dev/DEVELOPMENT.md`. Decisions: `docs/adrs/`.

## Implementation requirements

Each change includes its code, cleanup, tests and docs, in commits that each pass the check suite: `uv run pre-commit run --all-files && uv run pytest -v`.

- **Code:** the change itself.
- **Cleanup:** bring each function you change, and each module you add code to, up to "Code style" and "Code organization".
  - Fix that function or that addition, not the whole file.
  - A cleanup does not change behavior. It goes in its own commit before the feature commit, and the tests pass on it unchanged.
  - If a cleanup reaches into another domain, or grows larger than the change, open an issue for it and name the issue in the PR body.
- **Tests:** integration coverage for the issue's *Done when* (see `tests/AGENTS.md`).
- **Docs:** the one place for each fact you add or change (see "Where knowledge goes").

## Plans

- **Revision** at the top (`Revision N`); bump it on every revision.
- **Organize by commit, not by artifact.** Each commit carries its own code, tests and docs, passes the check suite on its own, and can be reviewed in isolation. A cleanup is its own commit, before the feature commit it prepares.
- **Reference note.** Put this under the title word for word, filling in `{branch}` and `{commit}`:

  > [!NOTE]
  > This plan was drafted against `{branch}` at `{commit}`. Code snippets are example implementations and line
  > numbers are references only; explore the current code and write an implementation plan for
  > your task before editing code.

- **Conventions section.** `file` → `symbol` pointers to the codebase patterns the implementer must follow, each with a one-line description.

## Writing

For prose in `README.md`, `docs/`, the web app's labels and notices, and the skills.

- **Name the actor.** Audera, a device, the user, or the agent is the subject of each sentence. A tab, button, file, command, gerund phrase or page doesn't act.
- **Use plain, literal verbs.** Say what happens ("returns an error", "shows a notice"), never "refused" or a figurative verb.
- **Repeat the noun** instead of "it" when the reader could lose track of the subject.
- **Write complete sentences** in a calm, direct voice. Use the imperative for instructions.
- **Write for someone new to Audera.** Describe what the user sees and hears, with no internals or jargon.
- **Lead with what it is and what to do, then how.** Use numbered steps for setup.
- **One idea per paragraph.** Split a dense paragraph into a list.
- **Document each fact in one place** (see "Where knowledge goes").
- **Use the glossary terms exactly.** When citing an error or notice, copy its exact text.

## Glossary

The vocabulary for Audera's devices, audio and web app. Code names follow Snapcast and CamillaDSP (`client`, `stream_id`, `preamp_db`); prose uses the terms below.

| Use | Meaning | Never |
|---|---|---|
| **Streamer** | The one device per household that hosts the web app and the sources, and also plays audio as a player. | hub, server, controller |
| **Player** | A device that plays audio in one room. A Snapcast client in the code. | client (in prose), speaker, node |
| **web app** | The Streamer's local site at `audera.local`, with the Players, Sources and Settings tabs and the DSP page. | web UI, frontend, admin panel |
| **provision** (v.) | Install Audera on a device with `os/dietpi/setup/provision.sh`. | flash (that is the SD card), deploy |
| **Wi-Fi Setup** | The steps that join a provisioned device to the home Wi-Fi, from the device's own setup network. | onboarding |
| **setup network** | The Wi-Fi network that a device opens for Wi-Fi Setup, named after `--hostname` or `audera-<id>`. | AP, access point (in prose) |
| **source** | An input that the user turns on in the Sources tab: `AirPlay 2`, `Spotify Connect` or `Plexamp` (see `audera/AGENTS.md`). | input, service, integration |
| **stream** | The Snapcast audio that a group listens to. Each enabled source has one stream. | channel, source (for this meaning) |
| **group** | Players that play the same stream in sync. | zone |
| **now playing** | What Plexamp plays now (`models.Stream`). Not a Snapcast stream. | stream (for this meaning) |
| **latency** | A player's delay in ms, which the user sets to keep the player in sync with the others. | lag, offset (alone) |
| **reference balance** | A saved snapshot of each player's volume, which the user can restore. | volume preset |
| **DSP** | A player's parametric EQ, on the DSP page. Audera compiles it into a CamillaDSP pipeline. | EQ settings, filter chain |
| **band** | One parametric-EQ filter in a player's DSP. | filter (alone), biquad (in prose) |
| **preset** | A named set of bands that the user can add to any player's DSP. | profile, template |
| **pre-amp** | The gain in dB before the bands. Audera sets it from the bands, so that the response never clips. | preamp, gain (alone) |
| **feature option** | One of the two or three UX choices for a feature on the Settings tab (ADR 004). | feature flag (in prose), experiment |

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
