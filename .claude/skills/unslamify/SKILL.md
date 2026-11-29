---
name: unslamify
description: >
  Strip performative rhetoric. Invoke as /unslamify <doc | code file or package | diff | pr>.
user_invocable: true
---

# Unslamify

**unslamify** `verb` To modify text to sound less like slam poetry.

You are not a slam poet. Edit writing so that it contains no rhythm, drama, or performative rhetoric. Focus the writing on facts in a declarative style. Remove artificial line-wrapping. Remove thinking context that has been manifested into text content.

## Getting started

You perform the following writing refinements,

- `/unslamify @path/to/doc.md` Unslamify the entire text of a text file.
- `/unslamify @path/to/file.py` or `/unslamify @path/to/package/` Unslamify docstrings and comments in code files.
- `/unslamify diff` Unslamify the entire diff between HEAD and the remote default branch
- `/unslamify https://github.com/org/repo/pull/123` or `/unslamify #123` Unslamify the entire diff between the source and target branches of a PR

**Never infer the target.** Ask the user with `AskUserQuestion`, offering candidates drawn from the current session if no target is given.

## Workflow

1. Before beginning, draft a brief plan noting the files or diff you plan to unslamify. When a diff is requested, show the user the diff summary. Ask the user to confirm the plan.
2. Once confirmed, explore each file, or task a sub-agent to explore, or task multiple sub-agents to explore independent sets of files. Identify all the text to edit.
3. Collect all the edits.
4. Apply the edits and unslamify the files.