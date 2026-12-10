# evals/cases/reference/

Cases for the reference agent, one per layer, plus one prompt-injection case.
Each case scripts the model's turns (ScriptedModel) and the human reviewer,
and states what the run must show. Synthetic data only (ADR 0005); the
documents they read live in tools/src/shipyard_tools/reference/fixtures/.
