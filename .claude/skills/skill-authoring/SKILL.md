---
name: skill-authoring
description: Create, audit or revise a repository skill so it teaches a repeatable engineering task with correct paths, decisions and verification. Use for skill quality, coverage and conflicting instructions. Do not use for ordinary code documentation.
---

# Skill authoring

A skill teaches one repeatable engineering task. It is not a substitute for knowing Python, Git, testing or system design.

## Write or revise

1. Read the current skill and its real callers, referenced files and commands. Identify a concrete failure it should prevent. Check related skills and CLAUDE.md for contradictions before changing instructions.
2. Describe when the skill applies, what the engineer needs, the sequence of work and how to verify the result. Include the relevant engineering judgment: for example, what makes a test useful or when an existing library should replace custom code.
3. Use plain engineering English and actual paths, symbols and commands. Avoid vague instructions and arbitrary quotas on lines, tests, classes or documentation. Keep steps concise, but include enough detail to prevent the observed failure.
4. Keep shared rules in one place. Link to the coding standard, documentation specification or actual operating commands rather than duplicating them. Keep one canonical skill in .claude/skills/ and a matching frontmatter plus pointer in .agents/skills/.
5. Include a realistic example for a non-obvious task. A template must demonstrate the intended quality, not just required metadata. Use actual repository examples or explicitly label an illustrative example.
6. Review existing skills when adding one. Merge overlapping procedures rather than increasing the number of skills for the same task.

## Check

- Verify that name matches the directory, frontmatter contains name and description, and both entry points lead to the same procedure. Open referenced files and check the commands against actual configuration.
- Walk through a representative request, a failure case and a request that should not trigger the skill. Check that the instructions lead to the correct result without ignoring an existing contract or forcing unnecessary work.
- Run the applicable existing verification, not new software tests that assert skill wording or file inventories.
- Record observed failures, changes and limitations in the PR. Evaluate real agent executions before claiming improved agent efficiency. Do not confuse a manual review with empirical validation.
