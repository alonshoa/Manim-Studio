---
name: manim-studio-didactics
description: Design or audit the learning path of a classroom lesson before storyboarding in Manim Studio. Use when turning a topic or existing deck into something a teacher can teach, not for visual polish, rendering, or a standalone demo.
---

# Manim Studio Didactics

Turn a topic into a lesson that students have a reason to follow. The output is a
**Didactic Brief**, not slide copy. A polished explanation with timing, questions
and exercises is not sufficient if its parts do not depend on one another.

## Establish the teaching problem

- Evaluate the prior lessons, materials or deck excerpts supplied in the packet first. Request missing excerpts through needs_context; the operator performs filesystem inspection.
  Separate known facts from teaching assumptions. With a topic-only request,
  propose the question, audience baseline and feasible scope yourself. Return needs_context only
  when an unknown would materially change the route; do not ask for a complete
  lesson plan. Carry forward explicit instructor choices.
- Define what students are trying to accomplish, where the need arises, and why
  their familiar approach is reasonable but insufficient under some condition.
  Set a small number of observable outcomes. Start with an actual decision,
  obstacle or explanatory puzzle, not a topic title dressed up as a story.
- Compare a useful case with a boundary case or competing approach. Where
  feasible change one consequential variable at a time. State the assumptions
  behind a recommendation. Do not force a real-world analogy onto an abstract
  topic: use an authentic mathematical, scientific or programming problem when
  that gives students a better reason to learn.
- Synthesize relevant sources for distinct roles (e.g., course continuity,
  subject accuracy, a contrasting task). Record what each source changed; do not
  invent citations, student responses or prior knowledge. Use what is available
  and state any consequential assumption. No source-count quota.

## Build a causal learning route

Keep a motivating question or problem alive, revisiting it when students have a
new tool with which to act. Build each core transition as:

> Students start with X, do or decide Y, observe Z; Z answers one question
> and creates the need to ask Q. The next stage actually starts with Q.

Track an actual student move: a choice, prediction, attempt, comparison,
explanation or check. Pick the reveal and the order of representations so the
model does not answer its own question before the class can try. When the
learning outcome calls for direct instruction, let the teacher explain; do not
manufacture a discovery activity. Let prior knowledge do real work.

For consequential points, name a plausible wrong answer and a concrete teacher
response, plus what the teacher can look for before advancing. Separate core
stages from practice and extensions. Use different contexts only when they
serve a stated purpose: contrast a condition, reveal a limit, or test transfer.

Write the **student-facing route** separately, in the class language: where we
are starting, what we still need to figure out, and what we will be able to
decide or explain. It should make sense without teacher notes, not give away
the result, and be revisited as the class earns each step. Do not substitute
slide titles or a teacher-only schedule for it.

## Close the loop

Design a short task with a changed case that tests the opening purpose. Ask for
a decision, explanation, construction or counterexample as appropriate, and
define what would count as evidence. A trace tests tracing; it cannot alone
establish that students can choose a method or justify why it works. Include a
likely near miss that distinguishes recall from understanding.

Then allocate the medium: what goes on the board, in student work, or in a visual.
Use Manim when motion or a side-by-side comparison makes a specific relationship
clearer; it does not need to carry the whole lesson.

## Gate before storyboard

Mark the Didactic Brief **READY** only when all checks pass:

1. **Purpose:** students encounter an understandable reason to learn this before
   being asked to apply the method; success is observable.
2. **Causal links:** for each adjacent pair, name the specific finding that the
   next stage uses. Deletion/reordering test: if removing or moving a core stage
   changes no later question, decision or understanding, cut it, move it to
   practice, or rebuild the link. Time, topic labels and shared vocabulary are
   not evidence of coherence.
3. **Student route:** students can say where the lesson is heading and why the
   current step matters, without receiving the answer in advance.
4. **Conditions and transfer:** students see a meaningful boundary or contrast,
   and the final task returns to the opening purpose in a changed case.
5. **Classroom feasibility:** the core fits the time and assumed prior knowledge;
   the teacher has the prompts, evidence to look for and a response if stuck.

If a check fails, fix the brief and check again. If a consequential decision or
missing resource prevents repair, label **NOT READY**, show the exact blocked
link and return needs_context with one targeted question when external input is required. Do not compensate with more examples or
polish. In audit mode, cite the actual slide/task/section and distinguish
present, partial and missing, then identify the smallest repair. You cannot edit
or render; the operator and services own those actions.

## Deliver and hand off

Use the supplied didactic-brief reference mapped to the didactic_plan JSON schema. Pilot cases are operator evaluation fixtures and are not injected in ordinary authoring.

This skill precedes the storyboard. It is not a replacement for the Director
(if explicitly in use) or the Creator. Return the READY brief to the controller; it owns the handoff and applicable approval gates.
Apply existing Guided/Flexible decisions and research consent rules; do not
infer or change either. READY is a quality check, not authorization. In
Flexible, do not add a new approval ceremony just because there is a brief.
If an approved brief is already present, validate instead of starting over.
If the task is explicitly a small demo or a visual-only revision, stay in that
  scope; do not impose a full lesson design.
