# Scene Brief Template

Use this structure for the final planning output. Keep it specific enough for implementation, but do not write code.

## Scene Intent

Include:

- Logline: one sentence describing the scene.
- Audience and prior knowledge.
- Core goal: what the viewer should understand or feel.
- Final takeaway: the sentence the scene should make obvious.
- Scope: what the scene will not try to explain.

## Director Assumptions

List explicit assumptions made because the user did not provide enough detail. Include defaults for audience, style, runtime, scene type, language, assets, or math depth when relevant.

## Visual Language

Describe the visual system:

- Primary metaphor or spatial model.
- Color roles and emphasis rules.
- Motion style and camera behavior.
- Text and equation behavior.
- How attention is directed from beat to beat.

## Beat Script

Use this exact table shape:

| beat_id | purpose | screen state | action | timing | voice/text | implementation notes | acceptance check |
| --- | --- | --- | --- | --- | --- | --- | --- |
| intro | Establish the problem or hook. | Describe what is visible. | Describe movement and transition. | Example: 0:00-0:10. | Narration or on-screen text. | Manim-level handoff notes without code. | What must be true when reviewed. |

Beat guidance:

- Use stable lowercase snake_case or kebab-case beat IDs.
- Give every beat a teaching or emotional purpose.
- Keep each beat reviewable as a conceptual checkpoint.
- Include enough screen-state detail for another agent to implement layout and animation.
- Avoid vague actions like "animate nicely"; specify what changes and why.

## Narration And Text

Include:

- Suggested narration arc or short voiceover cues.
- On-screen text, labels, and equations.
- Language, RTL, font, and subtitle notes.
- Text density warnings if the concept is visually complex.

## Manim Studio Handoff

Include when targeting Manim Studio:

- Proposed deck ID and scene ID, if new.
- Existing target, if planning around one.
- Recommended base scene type: `Scene`, `Slide`, `ThreeDScene`, `StudioSlide`, or `HebrewSlide`.
- Renderer expectation: `manim` or `manim-slides`.
- Beat IDs and labels.
- Asset, font, parameter, and catalog metadata notes.
- Suggested draft validation or render command, when known.

## Acceptance Criteria

List concrete checks for the implemented scene:

- Narrative: the final takeaway is clear without extra explanation.
- Visual: the viewer can identify the main object, change, and result in every beat.
- Timing: important transformations are neither rushed nor static.
- Technical: scene type, renderer, beat IDs, fonts, assets, and catalog notes match the handoff.
- Review: draft render or beat review can confirm the planned behavior.
