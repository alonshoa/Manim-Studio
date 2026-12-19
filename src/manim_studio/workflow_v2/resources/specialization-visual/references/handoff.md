# Logical scene handoff

Python files remain the implementation source of truth. Propose stable logical
scene IDs, supported base scene and renderer hints, assets, fonts and parameters.
Do not invent authoritative paths or require targets to exist before planning.
The controller validates and materializes approved registrations using project services.

Use Scene for continuous motion, StudioSlide for checkpoints, HebrewSlide for
Hebrew text and ThreeDScene only when spatial depth matters. Define entry/exit
object state, data, symbol names and dependencies. A new scene reconstructs needed
state from its continuity contract; it does not inherit live mobjects from another run.
Independent scene tasks should use separate sources; shared-source edits are coupled.
Draft review, validation, rendering and export belong to services, not this agent.
