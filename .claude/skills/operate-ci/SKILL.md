---
name: operate-ci
description: Run, inspect or merge a CI job in EXP-019. Use when asked to test a change, run CI, refresh context, check a build result, merge a PR or measure a CI run. Do not use for implementing changes to the CI tool itself.
---

# Operate CI

1. Read the changed files and choose the smallest verification that covers the change. Use a standard PR or DEV job for normal cross-module software verification. Do not select unrelated workflows.
2. Submit one command at a time in permanent issue #63. Commands below use the current target revision. Use the existing explicit SHA form when the caller supplied a specific SHA.
3. Read the command reply and follow its linked run. A successful dispatch is not a successful build. Read `record.json` on the matching `build/pr-N` or `build/dev` branch; confirm the source SHA, run, attempt, selected workflows, conclusion and evidence.
4. Read only the failing test report or relevant log if a run fails. Correct the cause and rerun the affected workflow; do not rebuild unrelated outputs. Report completed results only.
5. For an authorized merge, verify the current candidate before `/ci merge PR`. After a DEV merge, verify DEV only as required; if a navigation refresh is requested, select `context`. MAIN promotion is a separate operation.

## Select work

| Need | Command |
| --- | --- |
| Standard PR verification | `/ci job pr PR` |
| One relevant pytest file or case | `/ci job pr PR ci-pytest PYTEST_SELECTION=PATH[::TEST]` |
| Python lint and format only | `/ci job pr PR ci-lint` |
| Behave only | `/ci job pr PR ci-behave` |
| Refresh DEV navigation | `/ci job dev context` |
| Standard DEV verification | `/ci job dev` |

- Replace PR and PATH with the actual number and test path; do not type placeholders. A normal PR/DEV job uses .ci/pr.yml or .ci/dev.yml and selects lint, pytest and Behave, not HTML or packages.
- Use `context` for changes that affect the navigation index. It generates eight YAML files, not HTML.
- Select `docs` only when HTML generation or website verification is required. Never add it merely because Markdown, YAML, code or a skill changed.
- Select `packages` only for requested packaging verification. Do not use the full MAIN job as a development test.
- Do not change job files just to select a one-off test. Do not add a new workflow or tool to work around an existing command.
- For timing, use `/ci timing RUN ATTEMPT` on the exact completed attempt. For release, cleanup, custom jobs and publication, read the matching section of `ci/docs/operations.md`.

## Read outputs

Read `record.json` first, not an entire build branch. The root record describes the latest job only. Read output/<workflow>/record.json for that workflow's own revision, attempt, result and parameters. Do not combine independent workflow records as proof of one successful build. Read logs/build/ for up to ten recent logs. Read the navigation index on `doc/<target>` when needed. See the [build output](../../../ci/docs/architecture/publication.md#storage) layout.
