---
name: write-use-cases
description: Add or change a use case in docs/use-cases.yml. Use when asked to describe what a user or another system wants to accomplish with the software. Do not use for requirements, architecture, development instructions or test cases.
---

# Write use cases

Provisional: not yet tested on real agent runs.

Use cases are input to system requirements (`docs/documentation-spec.md`, sections 2 and 4). Resolve paths relative to the product using `AGENTS.md`.

## 1. Find the use case
1. Identify the system being described and its users. If a tool is also used to develop itself, distinguish that use from its use on other projects. Start with the user's stated priorities.
2. Read the user's request and existing use cases. Identify what the actor provides and wants to obtain.
3. Name the result with a verb and an object: "Calculate the duration of an interval", not "Use the library".
4. Describe an independently useful result, not a vague activity. For a build tool, "Test the CI tool itself without building the consumer project" is a use case; "Check a change before opening a PR" does not say what must be tested.
5. Combine variations that achieve the same result. Split cases when the actor can request a different result independently.
6. For existing software, check the relevant interface and system requirements. Do not invent supported behavior.

## 2. Format
Write one entry per use case in `docs/use-cases.yml`.

```yaml
use_cases:
  - id: uc-01
    title: Determine whether a tick belongs to an interval
    actor: Calling application
    input: A valid half-open interval and an integer tick.
    flow:
      - The application requests membership for the tick.
    result: "For interval [2, 5), tick 4 returns true and tick 5 returns false."
    alternatives:
      - when: The application supplies a noninteger tick.
        result: The library rejects the input.
```

Required fields: id, title, actor, input, flow and result. Alternatives are optional; add them only if they change the result. Use the next unused ID; never reuse an old one.

## 3. Write the flow
- State what the actor provides, requests and receives. Use an ordered YAML list for the steps.
- Describe the result so the actor can tell whether the operation succeeded. Include a concrete input and expected output where useful.
- Do not repeat the title in a separate goal field.
- Leave class names, internal call sequences, algorithms and exact commands to their own documents. If testing is the purpose of the software, describe the requested test scope and observable result, not the internal test procedure.
- Include relevant rejected inputs and unsuccessful outcomes. Do not turn every boundary value into a separate use case.

## 4. Check
1. The YAML loads: `python -c "import yaml; yaml.safe_load(open('docs/use-cases.yml'))"`.
2. Each ID is unique, each case has an external actor and an independently useful result.
3. Compare each result and alternative with `docs/requirements/system.yml`. Report missing or conflicting requirements; use write-requirements when asked to change them.
4. Read each case without looking at the implementation. It must still be understandable.
