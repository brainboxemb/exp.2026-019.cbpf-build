---
name: skill-authoring
description: Write or shorten a SKILL.md that teaches an agent one specific task. Use when asked to create a skill, fix a skill that is too long or vague, or decide whether something belongs in a skill. Do not use for ordinary documentation.
---

# Skill authoring

Provisional: not yet tested on real agent runs.

## Rules for every line
- Content: would the agent do this correctly without the skill? If yes, delete the line. Keep it only if it gives a fact the agent cannot guess (exact command, path, convention), a constraint, or a check for a known failure.
- Language: write for an engineer who has not seen this repository. Use short sentences with one instruction each. Name the exact file, command or field, not a category. Avoid abstract words ("ensure", "appropriate", "holistic", "leverage") and undefined jargon. If a sentence cannot be checked, rewrite it so it can.
  - Vague: "Ensure the change is adequately verified."
  - Clear: "Run `pytest -q`. All tests must pass on the committed revision."

## Phase 1: write the first version
1. Write one sentence: the task, plus what a user would literally say to start it (e.g. "fix this bug in the parser"). If it describes two independent tasks, write two skills. This sentence becomes the description.
2. Describe how the task is done, in the order you would do it yourself: input, actions, result, and the check that proves the result. Open the repository to find the real tools, commands and paths. Never invent commands.
3. If the work has a fixed form, put the template in the skill: file structure, fields, naming rule, one example. Do not make the agent infer conventions from existing files.
4. Place each fact once. A fact that more than one skill needs goes in `docs/documentation-spec.md` or `AGENTS.md`, and the skill links to the exact section number. A fact that only this skill needs, including its templates, goes in the skill. Open the linked section and check that it contains the fact. Do not create extra files only to move text out of a skill.
5. Write the description (max 1024 characters): what the skill does and when to use it, in the user's words. Add "Do not use for ..." for the nearest confusable task.
6. Keep the body at about 60 lines. Use imperative steps and one default per step, no menus. Move rarely needed detail to `references/` and state when to read it. Go over 60 lines only for templates and for instructions that pass the content rule above.

## Phase 2: improve from use
1. Run the task with the skill 2-3 times. Ask the user for the transcripts or keep the execution records.
2. Mark in each run: unnecessary file reads, failed commands, corrected decisions, skipped checks, instructions the agent ignored or did not need.
3. Add an instruction if the failure occurred at least twice, or if it does damage even once (e.g. editing a test to make it pass). Delete instructions the agent did not need, unless they guard against a rare, damaging failure.
4. Claim improved efficiency only after comparing with a run without the skill.

## Check before delivering
- Name equals directory name: 1-64 lowercase letters, digits or hyphens; no leading, trailing or double hyphens. Frontmatter has `name` and `description`. Run `skills-ref validate <dir>` if available.
- Every referenced path exists, and every section number the skill links to exists in the target document. Run the commands and templates in the real environment. Report anything you could not run.
- Read the skill as a new colleague. Mark each sentence where you would have to ask a question. Rewrite it.
- Try three requests: a typical one, a boundary case, and an unrelated one that must not trigger the skill.
- Keep "Provisional" until real agent runs have been evaluated. Manual review does not count.
