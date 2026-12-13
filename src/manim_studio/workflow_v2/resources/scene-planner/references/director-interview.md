# Director Interview

Use this reference to ask only the questions that materially improve the scene brief. Start with the essential set. Add optional questions only when the user's request is vague, high-stakes for interpretation, or visually under-specified.

## Question Rules

- Inspect available repo or scene context before asking discoverable questions.
- Ask no more than 3 questions at a time unless the user requests a deeper interview.
- Prefer questions that choose between meaningful creative or technical tradeoffs.
- Do not ask for details that can be represented as assumptions without harming the plan.
- If the user asks for code before a plan exists, ask the minimum director questions first and state that implementation should follow the brief.

## Essential Questions

Use these when the prompt does not already answer them:

1. Audience and prior knowledge: Who is this for, and what do they already understand?
2. Core message: What should the viewer understand or feel by the end?
3. Scene format: Should this be a continuous Manim `Scene`, a checkpointed `Slide`, a `ThreeDScene`, or should Codex choose?
4. Visual metaphor: Should the explanation use graphs, geometry, physical motion, symbolic algebra, concrete objects, data, or another metaphor?
5. Language and text: What language should on-screen text or narration use, and are there font or RTL requirements?
6. Runtime and pacing: Should the scene be a short punchy clip, a teaching segment, or a paced slide walkthrough?

## Optional Question Bank

### Intent

- What misconception should this scene correct?
- What is the exact final takeaway sentence?
- Should the scene persuade, teach, demonstrate, compare, or reveal?

### Audience

- Is this for beginners, technical viewers, children, executives, students, or a mixed audience?
- What vocabulary should be avoided?
- Should the scene assume mathematical notation comfort?

### Visual Style

- Should the tone be clean and academic, cinematic, playful, minimal, technical, or dramatic?
- Should visual emphasis come from motion, color contrast, camera movement, labels, or progressive construction?
- Are there brand colors, existing assets, or visual references to respect?

### Pedagogy

- Should the scene begin with an intuition, a problem, a surprising result, or a definition?
- What should be hidden at first and revealed later?
- Where should the viewer pause and think?
- What should be repeated visually to support memory?

### Pacing

- How long should the scene be?
- Should each beat be independently renderable for review?
- Should the scene include pauses for live explanation or move continuously?

### Technical Constraints

- Is this intended for Manim Community, Manim Slides, or Manim Studio?
- Should beat IDs be planned for targeted rendering?
- Are there known assets, fonts, equations, data, or parameters?
- Are there constraints around 2D vs 3D, LaTeX availability, Hebrew/RTL, or render speed?

## Proceeding With Assumptions

When the user does not answer and the request is still implementable, make assumptions explicit in `Director Assumptions`. Use conservative defaults:

- Audience: motivated beginner with basic context.
- Format: `Scene` for continuous animation, `Slide` when teaching checkpoints or presentation flow are requested.
- Style: clean educational visuals with restrained motion.
- Runtime: 60 to 90 seconds for a teaching scene, 20 to 40 seconds for a simple concept.
- Text: minimal labels and short narration cues.
