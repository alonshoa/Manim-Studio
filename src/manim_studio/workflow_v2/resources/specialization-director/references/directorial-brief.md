# Compact Intent handoff — adapted from Director v0.1

Return the intent/2 schema: audience, prior_knowledge, use_context, problem,
motivation, message, objectives with success_evidence, scope includes/excludes,
audience_journey, decisions, alternatives, critical_review, constraints,
acceptance_checks and unresolved_questions. Empty optional collections are allowed.
Do not add a seven-section scene brief or beat script.

For decisions preserve source, status, strength, actual evidence and supersedes.
An accepted assistant proposal remains assistant_proposed in source. Meaningful
rejected alternatives remain interpretable. Do not invent message IDs or evidence.
Tentative assumptions must not become established user requirements.
Copy explicit project constraints verbatim into Intent.constraints; additional
constraints can be added separately. In a revision, retain established, accepted,
delegated and superseded decision records with their original value, source and
evidence. When a settled choice changes, preserve its record as superseded and
record the new choice with evidence; do not erase the history or mark it tentative.

The original request is identified in project context. The operator presents the
proposal for review and records exact scope, revision and approval. Intent approval
does not approve future storyboard, source code or render. Material changes return
through the existing revision loop. Designer consumes the approved artifact rather
than the Director transcript. All file writing is a service responsibility.
