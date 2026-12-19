# Pilot protocol — v0.1

Goal: test whether an opt-in Leading Director adds meaningful creative value without intent drift or excessive interaction. This is a small exploratory comparison, not statistical proof.

## Setup

Copy the skill directory into `.agents/skills/manim-studio-director/` at the repository root. Do not change Creator, AGENTS.md, CLI, MCP, database or extension for the pilot. Restart/reload the agent if necessary to discover the skill, or explicitly reference its SKILL.md path. Use the same repository revision, model, authoring mode (explicit Guided), language, output format, user and comparable budget for control and experimental variants. Use independent project/deck copies and separate conversation/research sessions per run. Do not feed one run's output to the other.

If the user agrees to research capture, use the existing Creator research lifecycle. Verify active capture and binding before the experimental prompt. Explicitly select the pilot's `research-inputs/` directory in Configure Capture Scope (not collected by default); verify the preview. Save each approved brief and review form in the selected scope using distinct revision/run names. Use the existing checkpoint UI or the documented research artifacts API, verify actual retention, and finish/export with user approval. See `docs/concepts/research-artifacts.md` and the Creator skill. If capture is declined or incomplete, mark the run accordingly; manual notes are not evidence of complete capture. Do not invent new event types or claim research captures every turn.

## Two cases (same content prompt in both arms)

Case 1 — an intentionally open teaching goal:

> אני רוצה להכין מצגת קצרה לתלמידי תיכון שמסבירה חיפוש בינארי במערך ממוין. התלמידים מכירים מערכים ולולאות. המצגת מיועדת לשיעור בכיתה, בערך 5–7 שקפים.

Case 2 — a relatively mature intent, testing restraint:

> אני רוצה מצגת קצרה לתלמידי תיכון שמסבירה הכנסה לראש רשימה מקושרת ב-Java. התלמידים כבר מכירים Node והפניות. הצג רשימה עם שלושה איברים וצומת חדש, המחיש קודם את שינוי next ואחר כך את שינוי head, ורק לאחר ההמחשה הצג את הקוד. השתמש ב-Node<T>, ללא הכנסה לסוף וללא דיון בסיבוכיות. בערך 4–6 שקפים, לשיעור בכיתה.

For each case privately write your own intended takeaway, required constraints and what is negotiable before either run. Do not expose this evaluator note to one arm only. If asked, respond naturally and consistently with the initial intent; log any genuinely changed preference rather than retroactively rewriting it. Case 1 may reveal creative contribution; Case 2 should often need little intervention and no material deviation.

## Run variants

A — Control: use the normal Creator in Guided mode with no Director. Give the case prompt as-is after setup; approve/revise the teaching narrative and storyboard normally. Stop at approved storyboard for the first comparison.

B — Experimental: explicitly invoke `.agents/skills/manim-studio-director/SKILL.md` and give the identical case prompt. Agree on an approved brief, then explicitly request Creator handoff in Guided mode. Approve/revise its narrative and storyboard normally. Stop at approved storyboard.

Do not use prior briefs, outputs or reviewer notes as extra inputs to either arm. Counterbalance run order if possible (Case 1 A then B; Case 2 B then A), acknowledging the same user's learning/order effects. Keep separate records for Director-only interactions and full workflow interactions; do not count mode selection or research initialization as creative dialogue. Optionally render after reviewing both plans if the comparison is useful; compare rendered results separately and at identical quality/settings. Rendering is not required to complete the planning pilot.

## Evaluation (record before viewing the competing output when possible)

Run ID, case, arm, repo commit, model/version (reported), mode, capture status, original prompt, final brief if any, approved narrative/storyboard paths, substantive user turns, setup turns, active elapsed time (if measurable), tokens (if actually measured), and revision count. Mark unavailable measurements N/A; do not infer time or tokens from message length. Review artifacts without arm labels where feasible. Scores are human judgments (1 = poor, 3 = adequate, 5 = strong); use concrete evidence, not the Director's self-rating.

| Measure | Score or count | Evidence |
| --- | --- | --- |
| Intent fidelity: original goal plus explicitly accepted changes | 1–5 | |
| Creative value: helpful, specific choices, not just novelty | 1–5 | |
| Pedagogical value: clarity, accuracy, audience fit | 1–5 | |
| User agency: user feels in control, not steered | 1–5 | |
| Unauthorized material deviations | count + examples | |
| Accepted useful creative contributions | count + examples | |
| Unnecessary interventions / repeated questions | count + examples | |
| Interaction cost: substantive turns and perceived effort | count + 1–5 burden (1 low, 5 high) | |
| Rework: narrative/storyboard revision requests | count | |
| Final preference and reason | A / B / tie | |

Provisional decision criterion (not a statistical threshold): retain the skill for iteration if neither case has an unauthorized material deviation, the experimental direction offers a concrete benefit in at least one case, and the added effort is acceptable to the user. A short or unchanged direction is a success on Case 2 if it preserves the user's plan. If not, revise the interaction policy based on the recorded failure, not the desired score. With two topics and one evaluator, results are only exploratory.
