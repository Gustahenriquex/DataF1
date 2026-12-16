# ADR-002: Chronological Splitting & Leakage-Safe ML Validation

- **Status:** Accepted
- **Context:** Random K-fold splits on F1 race data leak future car upgrades, circuit baselines, and driver form into past predictions.
- **Decision:** Enforce strictly shifted prior-race feature engineering (`race_order_key` ordering) and chronological train/test cutoffs with automated `assert_temporal_integrity` guards.
- **Consequences:** Evaluation metrics reflect realistic out-of-time generalization rather than optimistic leakage.
