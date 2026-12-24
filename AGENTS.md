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

The `audera` package has four layers. A module imports only from its own layer and the layers below it.

1. Front-ends: `cli/` and `ui/`.
2. Domains: `domains/` (DSP and sources).
3. Boundaries: `clients/` (Snapserver, CamillaDSP and Plexamp), `services/` (changes to the host) and `dal/` (stored state).
4. Leaves: `models/`, `errors.py`, `io.py` and `settings.py`.

- Put a rule that the CLI and the UI both follow in one function, in the domain that owns the state, and call that function from both. Put a derived condition in one function, and don't copy it inline.
- Add new state as a field on the model or the DAL that owns it. Read and change the state through that module's functions.
- Use a `Literal` or an `Enum` value for a new kind or mode, not a `bool`.
- Write each function to do one step. Split a function longer than about 80 lines, or a module longer than about 1,000 lines, at a boundary that the code already has.
- Add an abstraction only when it has a second caller.

## Conventions

- Follow simplicity as a design goal, e.g. "the least buggy code is the code never written"
- Pin every direct dependency in `pyproject.toml` to an exact version (`==`) that matches `uv.lock`; a bump changes both files

## Where knowledge goes

Put each fact in the first of these places that can hold it:

1. The code: a type, a name or a docstring.
2. A test.
3. This `AGENTS.md`.
4. A tree `AGENTS.md` (`audera/`, `audera/ui/`, `tests/`, `brand/`, `website/` or `os/dietpi/`), or an ADR for a decision.

Document each fact in one place, and link to that place from anywhere else. These docs hold the user-facing facts:

- CLI commands and flags: `docs/dev/CLI.md`.
- Device setup: `docs/getting-started.md`.
- Web app features: `docs/features.md`.
- Local development: `docs/dev/DEVELOPMENT.md`.
- Decisions: `docs/adrs/`.

## Implementation requirements

Include the code, the cleanup, the tests and the docs in each change. Each commit passes the check suite: `uv run pre-commit run --all-files && uv run pytest -v`.

- **Code:** the change itself.
- **Cleanup:** in each function that you change, and in the code that you add to a module, fix each break of "Code style" and "Code organization". Don't fix the rest of the file.
  - Put each cleanup in its own commit, before the feature commit. A cleanup doesn't change behavior, and the tests pass on it with no changes.
  - If a cleanup changes code in another domain, or is larger than the change, open an issue for it and name the issue in the PR body.
- **Tests:** integration tests for the *Done when* of the issue (see `tests/AGENTS.md`).
- **Docs:** update the one place for each fact that you add or change (see "Where knowledge goes").

## Plans

- **Revision:** put `Revision N` at the top of the plan, and increase N for each revision.
- **Commits:** organize the plan by commit, not by file type. Each commit includes its own code, tests and docs, passes the check suite, and can be reviewed alone. Put each cleanup in its own commit, before the feature commit.
- **Reference note:** put this note under the title, word for word, with `{branch}` and `{commit}` filled in:

  > [!NOTE]
  > This plan was drafted against `{branch}` at `{commit}`. Code snippets are example implementations and line numbers are references only; explore the current code and write an implementation plan for your task before editing code.

- **Conventions:** add a Conventions section with `file` → `symbol` pointers to the code patterns that the implementer follows, and one line of description for each.

## Writing

These rules apply to the text in `README.md`, `docs/`, the web app's labels and notices, and the skills.

- Make Audera, a device, the user or the agent the subject of each sentence. A tab, a button, a file, a command, a gerund phrase or a page doesn't act.
- Use plain, literal verbs. Say what happens, such as "returns an error" or "shows a notice". Don't use "refused" or another figurative verb.
- Repeat the noun instead of "it" when the reader could lose track of the subject.
- Write complete sentences in a calm, direct voice. Use the imperative for instructions.
- Write for a reader who is new to Audera. Describe what the user sees and hears, with no internals or jargon.
- Start with what a thing is and what to do with it, then explain how. Use numbered steps for setup.
- Put one idea in each paragraph. Split a dense paragraph into a list.
- Document each fact in one place (see "Where knowledge goes").
- Use the glossary terms exactly. When you cite an error or a notice, copy its exact text.
- When an instruction or a description in the web app names a tab, show the tab's icon before the word, with `_shared.tab_name`. Don't add an icon to a dialog title or a button.
- Use ASD-STE100 verbs, extended with audio verbs such as play, stream, mute and fade. Use "is playing" to say that something plays now, such as "Wake up is playing". This is the one "-ing" form.

## Glossary

Use these terms in prose. Names in the code follow Snapcast and CamillaDSP, such as `client`, `stream_id` and `preamp_db`.

| Use | Meaning | Never |
|---|---|---|
| **Streamer** | The one device per household that hosts the web app and the sources, and also plays audio as a player. | hub, server, controller |
| **Player** | A device that plays audio in one room. A Snapcast client in the code. | client (in prose), speaker, node |
| **web app** | The Streamer's local site at `audera.local`, with the Players, Sources, Automations and Settings toolbar, and the DSP page. | web UI, frontend, admin panel |
| **provision** (v.) | Install Audera on a device with `os/dietpi/setup/provision.sh`. | flash (that is for the SD card), deploy |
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
| **automation** | A PlexAmp playlist that Audera plays on chosen players for a set time, with a fade in and a fade out. | schedule (for the whole thing), alarm, routine |
| **in use** | A player that an automation plays on, or keeps muted on PlexAmp, while the automation plays. A move, Mute or the on/off switch takes the player out of the automation. | held, locked, busy |
| **starter** | What starts an automation: **Schedule** (days and a time) or **Manual** (the user taps Start). | trigger |
| **household passcode** | The optional 4 to 8 digits that Audera asks for before the web app opens, once every 12 hours in each browser (`audera/domains/household.py`). | PIN (in prose), password |
| **feature option** | One of the two or three UX choices for a feature on the Settings tab (ADR 004). | feature flag (in prose), experiment |

## Issues

An issue holds one change that one PR can close. Before you open an issue, search the open issues with `gh issue list --search "<file or symbol>"`, and add to an issue that already covers the change.

- **Title:** Write one sentence that says what the user sees now, or what changes for the user, for example `Players that shared a group go back to one group after an automation`.
  - Follow the PR title rules: no issue number, no prefix such as `bug:`, and no trailing period.
  - Don't describe the work, as in `Fix the scheduler` or `Refactor players.py`.
- **Body:** Write these sections in this order, with the Writing rules and the Glossary:
  - `## Problem`: what happens now. For a bug, give the steps, the result and the expected result.
  - `## Direction`: the change you propose, if you know it. Name what is out of scope.
  - `## Done when`: each check that a PR must pass to close the issue, such as a test or a doc change.
  - The last line says where the issue came from, for example `Found in the review of #114 (finding 01M8MTGEJ44Y).`
- **Code:** Point at code as `file` → `symbol`, not as `file:line`, because line numbers change when the code changes.
- **Labels:** Add one type label and each area label that applies. `gh label list` shows each label with its meaning.
  - Type: `bug`, `enhancement`, `documentation`, `cleanup`.
  - Area: `web app`, `automations`, `sources`, `players`, `dsp`, `os`, `website`.
  - Status: `deferred`.
- **Keep the body current:** When a comment or a decision changes the scope, edit the body with `gh issue edit <n> --body-file <file>`. The body holds the whole *Done when*, so a reader doesn't need to read the comments.
- **Merge:** When another issue takes the scope, move the scope into that issue's body. Then close the issue with `gh issue close <n> --reason "not planned" --comment "Merged into #<m>."`.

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

Agents do not record memories: `entire brain remember` and `entire brain distill` are denied in the local, untracked `.claude/settings.json`, and the same file sets `ENTIRE_BRAIN_NO_EGRESS=1`. To find earlier sessions, run `entire search "<question>" --compact`.
