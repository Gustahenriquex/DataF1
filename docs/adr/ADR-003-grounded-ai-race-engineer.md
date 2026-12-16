# ADR-003: Tool-Grounded AI Race Engineer Architecture

- **Status:** Accepted
- **Context:** General-purpose LLMs frequently hallucinate lap times, pit losses, and race results.
- **Decision:** Restrict `AIRaceEngineer` to 8 typed analytical tools backed by `WarehouseService`, `MLInferenceService`, and `simulation`, verify every numeric token via `verify_numeric_grounding`, and provide a deterministic offline synthesizer fallback when no LLM API key is configured.
- **Consequences:** Zero fabricated numbers, auditable tool provenance, and full offline testability across a 30-question benchmark.
