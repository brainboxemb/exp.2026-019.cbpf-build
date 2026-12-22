---
name: skill-authoring
description: Write or shorten a SKILL.md that teaches one specific task. Do not use for ordinary documents.
metadata:
  author: brainboxemb
  version: "0.3.0"
  source: brainboxemb/exp.2026-020.python-project
  adapted_from: af2b4eeaafe7498704d696663a3059dffdf6c84c
---

# Skill authoring

Provisional: not yet evaluated on real agent runs.

- Keep only facts the agent cannot guess, exact conventions, constraints and checks for known failures. Write short checkable instructions; avoid vague abstract language.
- One skill, one task. Description states when to use it in user language and the nearest exclusion (max 1024 characters). Name matches directory, lowercase letters/digits/hyphens, 1–64 chars, no leading/trailing/double hyphen.
- Follow real task order: input, actions, result, check. Inspect existing commands and paths; never invent them. Put fixed forms and one example in the skill or a referenced asset.
- Keep facts once: shared documentation rules live in docs/documentation-spec.md, project binding in CLAUDE.md; link exact numbered sections. Canonical skills live in .claude/skills. .agents adapters only reference them. Keep metadata consistent. About 60 body lines; longer only for needed templates. Rare detail in references/ with a reason to read.
- Check every path, command and template; use skills-ref validate if installed. Report unexecuted checks. Review typical, boundary and unrelated trigger requests.
- Evaluate 2–3 real runs against a baseline without the skill: needless reads, failed commands, corrected decisions, skipped checks and ignored instructions. Add rules for repeat or damaging failures; delete unused rules except rare damaging risks.
- Do not claim improved efficiency or remove Provisional until real runs have been evaluated.
