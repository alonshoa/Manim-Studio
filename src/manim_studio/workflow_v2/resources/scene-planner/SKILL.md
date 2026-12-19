---
name: scene-planner
description: Plan, storyboard, script, structure, or prepare Manim and Manim Studio scenes before implementation. Use when Codex is asked for educational animation planning, director-style scene briefs, beat-by-beat scripts, visual explanations, Manim Slides structure, scene pacing, narration/text planning, or when a user asks to write scene code but the scene intent is not yet planned.
---

# Scene Planner

## Purpose

Plan Manim scenes with a director mindset before implementation. Produce a director brief that clarifies audience, meaning, visual logic, pacing, beats, narration/text, and Manim Studio handoff details. Do not write or modify scene code while using this skill unless the user separately asks to move from planning into implementation after the brief exists.

## Workflow

1. Ground in context before asking questions.
   - If working inside a Manim Studio repo, inspect available scene context first: `catalog/scenes.yaml`, relevant scene files, `docs/conventions.md`, beat definitions, and any registered target metadata.
   - If the user names a scene target, deck, concept, file, or class, inspect only the relevant local context needed to understand it.
   - If no registered target exists, treat the request as a new scene concept and keep the plan implementation-ready.

2. Ask essential director questions before drafting.
   - Use `references/director-interview.md` for the question bank.
   - Ask the smallest set of high-impact questions that would materially change the brief.
   - Prefer `request_user_input` when available. Otherwise ask concise plain-text questions.
   - If the user does not answer non-blocking questions, proceed with explicit assumptions rather than stalling.

3. Draft the director brief.
   - Use `references/scene-brief-template.md` as the output contract.
   - Use concrete visual and timing language: what appears, how it moves, when attention shifts, and why the beat matters.
   - Make the beat flow meaningful, not merely decorative. Every beat should advance understanding, tension, contrast, discovery, or recall.

4. Add Manim Studio handoff details.
   - Use `references/manim-studio-handoff.md` when working in or targeting Manim Studio.
   - Include likely scene type, renderer, deck/scene ID suggestions, beat IDs, language/font needs, asset notes, parameters, render profile expectations, and acceptance checks.
   - Keep the handoff useful for implementation without becoming code.

5. Stop at the planning boundary.
   - The final output is a pre-implementation director brief.
   - If the user asked for code, explain that the brief comes first and code can follow from the accepted brief.
   - Do not edit Python scene files, catalog metadata, baselines, or generated artifacts while this skill is active for planning.

## Required Output

Produce a director brief with exactly these top-level sections:

1. Scene Intent
2. Director Assumptions
3. Visual Language
4. Beat Script
5. Narration And Text
6. Manim Studio Handoff
7. Acceptance Criteria

The `Beat Script` section must include a table with these columns:

`beat_id`, `purpose`, `screen state`, `action`, `timing`, `voice/text`, `implementation notes`, `acceptance check`

## Resource Guide

- Read `references/director-interview.md` before asking questions or deciding to proceed with assumptions.
- Read `references/scene-brief-template.md` before writing the final brief.
- Read `references/manim-studio-handoff.md` when the scene is for Manim Studio, Manim Slides, registered scene targets, beats, or repo-native implementation.
