# Directorial brief and handoff contract (v0.1)

Use a human-readable Markdown document. Do not add a database, schema validator or mandatory JSON. Present the draft in chat first. The following is the minimal template; omit empty optional sections or say none. Preserve the original prompt, revision identity, actual approval, and material decisions. Write in the user's working language.

```markdown
# Directorial brief — [project/topic]
Version: 1
Status: draft | approved | skipped

## Original request
[Verbatim user request, or identifiable source plus excerpt if too large.]

## Agreed intent
- Goal:
- Audience / use context:
- Desired takeaway:
- Required constraints:
- Preferences:

## Direction
[Concise description of the intended audience experience, narrative order,
visual approach, and emphasis. No scene-by-scene storyboard required.]

## Decision record
| ID | Choice | Origin | Status | Evidence / rationale |
| --- | --- | --- | --- | --- |
| D1 | ... | user_stated / assistant_proposed / assistant_inferred | established / accepted / rejected / delegated / deferred / superseded / tentative | ... |

## Exclusions and delegated decisions
- Explicit exclusions:
- Decisions delegated or deferred to Creator:

## Open issues and assumptions
[Only consequential unresolved items; never present assumptions as accepted.]

## Approval
[Draft: awaiting explicit approval. Approved: record exact scope and a short
quote of the user's approval of this version. Skipped: record explicit choice.]
```

The decision table is meant to preserve important choices and meaningful rejected alternatives, not every chat turn. Do not fabricate evidence or mark the brief approved before receiving actual approval. If the user changes a material decision, produce a new draft revision and obtain approval before treating it as the new agreed direction. Never overwrite the earlier approved revision in a recorded pilot.

Suggested project-relative file: `research-inputs/directorial-brief-r01.md` (use an agreed location, unique run name if needed; file is not automatically retained by research). If not recording, a normal agreed planning path is fine. Do not create files outside the project without permission. The Director may save an approved brief only when asked/agreed; otherwise handoff can use the approved chat text.

## Handoff message

When the user requests authoring, use this instruction with the actual brief and request:

> Continue this task with `.agents/skills/manim-studio-creator/SKILL.md` in the already explicitly selected mode. Use the original user request and the approved directorial brief as agreed direction. Keep requirements and accepted choices intact, respect delegated decisions, and flag material conflicts before deviating. The brief is not approval of the teaching narrative or storyboard. Follow existing approval, research, render and validation rules. Do not re-open settled questions without a concrete reason. Do not start a new research session if the verified existing one belongs to this task.

No automatic execution or approval is implied by this message. A user may revise or reject direction later; they remain the authority.
