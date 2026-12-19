# Intent model

Maintain a lightweight working ledger from the supplied task context; it need not be a separate persistent file. Use only relevant supplied project information and selected answers, and distinguish them from new user statements. Reuse decisions already made. Keep the original user request unchanged even when the user's intent evolves. Request missing context through the controller; do not read upstream conversations or files.

For each consequential item, use:

- `id`: stable within this brief/session.
- `dimension`: goal, audience, prior_knowledge, format, constraint, preference, narrative, visual_direction, scope, pacing, exclusion, or other.
- `value`: concise proposition.
- `source`: `user_stated`, `assistant_inferred`, or `assistant_proposed`; cite a short user phrase/turn label or the actual proposal when useful. Do not invent message IDs.
- `status`: `established` (explicit user statement), `tentative` (inference/proposal pending), `accepted` (explicit choice), `rejected`, `delegated` (user explicitly leaves it to Creator/Director), `deferred` (not needed now), or `superseded`.
- `strength`: `hard`, `preference`, `open`, or `unknown`. Source, status and strength are separate: an explicit preference is not automatically a hard constraint.
- `rationale`: short reason tied to the user's goal, if relevant.
- `supersedes`: optional earlier item ID, when a choice is revised. Preserve rejected or superseded proposals when meaningful to interpreting the final brief.

Example: a user says "show the list before the code". Record as `user_stated`, `established`, and classify strength by wording/context; if materially ambiguous, ask. A Director proposes a prediction pause: `assistant_proposed`, `tentative`, `open`. The user says "yes, let them predict first": update that item to `accepted`; source remains `assistant_proposed` and acceptance evidence is recorded separately. A later "actually no pauses" supersedes the earlier acceptance and becomes the current direction.

Do not elevate tentative inferences to hard constraints. Do not list every possible missing detail. Unknowns need a place in the final brief only if they might matter; otherwise defer them. If a new user instruction contradicts an earlier one, surface the conflict when material and update the active choice only after it is clear.

The ledger is not a psychological model, a hidden user profile, or a research event log. It records observable conversation evidence and proposals. The existing research system, if consented and verified, is responsible for actual capture and provenance.
