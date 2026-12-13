# Manim Studio Handoff

Use this reference when the planned scene is for Manim Studio or should be implemented in a Manim Studio-style project.

## Repository Constraints

- Python scene files are the source of truth.
- Catalog metadata describes scenes for validation and tooling; it does not replace scene code.
- Generated output under `builds/`, `media/`, and `slides/` is local-only and should not be treated as source.
- Scene targets use `<deck_id>/<scene_id>`.
- Deck IDs and scene IDs should use stable lowercase ASCII names, preferably kebab-case or snake_case.
- Do not modify canonical scene files during planning.

## Scene Type Guidance

- Use `Scene` for continuous 2D animation.
- Use `Slide` or `StudioSlide` when the scene is a presentation walkthrough with checkpoints.
- Use `HebrewSlide` when Hebrew or RTL text should use the project Hebrew-capable text path.
- Use `ThreeDScene` when camera movement, 3D axes, surfaces, or spatial depth are essential to the explanation.
- Use `BeatMixin` or compatible beat planning when the scene needs named conceptual checkpoints.

## Catalog Handoff Notes

For a new Manim Studio scene, include implementation-ready catalog notes:

- `deck_id`
- `scene_id`
- likely `source_path`
- likely `class_name`
- `base_scene_type`
- `renderer`: `manim` or `manim-slides`
- `language`
- `description`
- `asset_notes`
- `font_notes`
- `parameter_notes`
- expected baseline path, if relevant

Do not invent exact paths when the repo layout is unknown. Suggest conventional paths instead.

## Beat Planning

Use beats when:

- the scene is long enough that reviewing the whole render is slow or vague
- the concept has clear teaching checkpoints
- a slide scene needs checkpointed review
- the user wants targeted iteration on a moment in the scene

Beat IDs should express teaching intent, such as `intro`, `setup_axes`, `tail_to_head`, `reveal_result`, or `compare_losses`.

## Render And Review Expectations

Prefer these validation ideas in the handoff when relevant:

- Validate catalog metadata before rendering.
- Use `draft` profile for iteration.
- Use `review` profile when layout and pacing artifacts matter.
- Use named beat rendering for focused review when beats exist.
- Reserve `final` profile for delivery-oriented output.

Example command forms:

```bash
studio catalog validate
studio validate <deck_id>/<scene_id>
studio render <deck_id>/<scene_id> --profile draft
studio render <deck_id>/<scene_id> --profile draft --beat <beat_id>
```

## Handoff Boundary

The scene planner produces intent, beats, and implementation notes. It should not produce Python scene code, direct catalog edits, render outputs, or staged patch proposals unless the user explicitly starts a separate implementation or editing task after planning.
