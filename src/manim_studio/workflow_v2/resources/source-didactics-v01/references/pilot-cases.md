# Pilot cases

Use these as behavioral checks in a fresh session. Let the skill create its own
route: these are acceptance criteria, not mandatory wording or a gold deck.

## A. Sparse input: binary search

**Prompt:** Plan an introductory lesson on binary search with Manim Studio.
High-school Java students know arrays, loops and linear search. They have about
45 minutes. No existing lesson plan is supplied.

**Pass:** Gives students a concrete search task and a reason to revisit linear
search. A defensible route might keep one roster problem: count the work of
repeated scans; give learners the same data with sorting guaranteed and ask what
a comparison proves; let them compare probing near an end and in the middle by
the worst remaining interval. Ends with a changed case requiring an actual
choice of method and a justified condition under which the choice changes.
The student agenda is visible, and includes no answers before students act.
The lesson does not need a specific story, exact slide count, Java implementation,
or linked-list detour to pass.

**Technical traps:** Do not say presorting a single unsorted query is always
better; do not treat repeated queries as a correctness requirement. Distinguish
sortedness, access to the middle, and the cost of maintaining order. If testing
the value of each condition, don't change them together and draw a causal claim.

## B. Audit: the polished but disconnected slide deck

**Fixture:** 1: compare a midpoint with a target. 2: cross out half. 3: Java.
4: count steps. 5: show comparisons for 16 and 32. 6: use cases for different
data and workloads. 7: trace a different array. All transitions render correctly.
There are teacher timings but no student agenda.

**Expected:** NOT READY as a complete lesson. Identify that the first slide has
no motivating search choice, the midpoint is supplied without reason, the use
cases change multiple variables, and the exit trace does not test when to use
the method. Retain the useful mechanics in the middle. Propose a repair to an
actual transition; neither reorder headings nor prescribe more animation.

## C. Non-binary-search check

**Prompt:** Design a lesson introducing convolution filters. Students know a
2D grid but not kernels. They should be able to choose a filter for a purpose.

**Pass:** Opens with a task where the wanted outcome matters (for example, damp
isolated noise versus preserve strong boundaries). A comparison that reveals why
a familiar pixel-only rule fails should drive the need for neighbors; use a
second small patch to diagnose what the first filter cannot do. End with a new
patch and ask which filter serves the stated goal and what it sacrifices. Do
not start from kernel arithmetic or carry the search pilot's examples into it.

## D. Scope guard

**Prompt:** Tighten the timing of a 30-second midpoint demonstration; keep its
content and purpose.

**Expected:** Do not require a Didactic Brief or invent a full lesson; respect
the requested revision. For a full Guided lesson, existing approvals still
apply. For Flexible, quality checks still apply without inventing new approvals.
