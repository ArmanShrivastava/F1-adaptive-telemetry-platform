# Pre-Streaming ML Handover

## Executive status

**READY FOR KAFKA AND REDPANDA INTEGRATION**

The synthetic data, session split, validation, River V1 implementation, ablation study, selected-model evaluation, local persistence, and online-update interface are implemented and verified. Kafka, Redpanda, MLflow, orchestration, and Kubernetes streaming components were not implemented.

## Completed project status

Completed:

- Reproducible synthetic race and ML-session generation.
- Pydantic lap and race-event schemas.
- CSV/JSONL export.
- Session-level train, fit, validation, and test splits.
- Constant baseline, River V1 comparison, and eight-model feature ablation.
- Frozen V1 final test evaluation.
- Reusable V1 feature transformation.
- River incremental prediction/update/persistence implementation.
- Data validation and session-overlap helpers.
- Unit tests for generation, schemas, splitting, validation, prediction, updates, and persistence.

No future streaming infrastructure was added.

## Current architecture

- `src/atp/generator/` creates and exports synthetic telemetry.
- `src/atp/schema.py` defines lap and race-event Pydantic models.
- `src/atp/model/split.py` splits session IDs without record-level overlap.
- `src/atp/model/features.py` defines the V1 feature contract.
- `src/atp/model/river_model.py` provides fit, frozen prediction, incremental update, and pickle persistence.
- `src/atp/model/validation.py` validates lap fields and session separation.
- `scripts/` contains executable data, comparison, ablation, training, and evaluation workflows.
- `data/generated/ml-v1/splits/` contains fit, validation, train, and untouched test partitions.

## ML data and methodology

The ML data contains 60 synthetic sessions, 20 laps per session, and three drivers per session. The teams are `spartans`, `vikings`, and `levi`. The pit-stop laps are excluded consistently from model fitting and scoring.

Partitions are:

- Fit: 38 sessions, 2166 normal laps.
- Validation: 10 sessions, 570 normal laps.
- Train: 48 sessions, 2736 normal laps.
- Test: 12 sessions, 684 normal laps.

The validation partition does not overlap fit, and test does not overlap train or validation.

The baseline is the mean lap-time residual anchor calculated only from training or fit records. River StandardScaler is followed by LinearRegression and learns only the residual from that baseline.

## Feature ablation results

All eight experiments reproduced and ran against the actual CSV files. The result file is `data/generated/ml-v1/ablation_results.json`.

| Experiment | Overall MAE | vs V1 | beats baseline sessions |
|---|---:|---:|---:|
| V1 | 0.2434 s | 0.0000 s | 8/10 |
| A | 0.2514 s | -0.0080 s | 7/10 |
| B | 0.2440 s | -0.0006 s | 8/10 |
| C | 0.2429 s | +0.0004 s | 8/10 |
| AB | 0.2506 s | -0.0072 s | 6/10 |
| AC | 0.2514 s | -0.0081 s | 6/10 |
| BC | 0.2443 s | -0.0009 s | 8/10 |
| V2 | 0.2512 s | -0.0078 s | 6/10 |

The comparison reproduced V1 at 0.2434 s and V2 at 0.2512 s.

Experiment C was the best validation result, but its 0.0004 s MAE improvement over V1 is not a convincing operational improvement. V1 remains the selected champion because it is simpler, already validated, and incremental-learning compatible.

No hyperparameter search was justified. StandardScaler plus LinearRegression is simple and sufficient.

## Interaction and limitation analysis

Observed evidence:

- V1 beat the constant baseline in 8 of 10 validation sessions.
- C beat V1 in only 4 of 10 validation sessions.
- Levi had 0.2877 s V1 MAE, worse than the 0.2727 s baseline.
- Spartans had 0.1879 s V1 MAE versus 0.2751 s baseline.
- Vikings had 0.2545 s V1 MAE versus 0.2791 s baseline.
- Medium tyres had 0.2521 s V1 MAE; hard tyres 0.2062 s; soft tyres 0.2937 s.
- Compound-specific age degraded overall MAE in this experiment and interactions with team/compound may explain its benefit on hard tyres and loss on medium and soft tyres.

Hypotheses, not confirmed conclusions:

- Levi's poor result may relate to the synthetic seed and the team's fuel, base-time, and soft-to-medium compound progression rather than an inherent team effect.
- Lap number, fuel remaining, and tyre age are structurally related in the simulator.
- Team and compound distributions are confounded, so single-column team or tyre scores should not be interpreted as isolated causal effects.
- There may be distribution drift between the 38 fit sessions and 10 validation sessions.

No target leakage was found in V1: lap number, tyre age, team, and tyre compound are available before completion. Prediction does not use `lap_time_s`.

## Final held-out test

The 12-session test split is genuinely separate from the 48-session training split and was not used for model selection. The freeze point was V1 retained after ablation.

Final V1 test results:

- Constant baseline MAE: 0.2596 s.
- V1 MAE: 0.2611 s.
- V1 RMSE: 0.3161 s.
- V1 relative to baseline: 0.0014 s worse.

Team MAE:

- Spartans: V1 0.2052 s versus baseline 0.2746 s.
- Levi: V1 0.2685 s versus baseline 0.2520 s.
- Vikings: V1 0.3095 s versus baseline 0.2524 s.

Tyre MAE:

- Hard: V1 0.2322 s versus baseline 0.3142 s.
- Medium: V1 0.2703 s versus baseline 0.2128 s.
- Soft: V1 0.2922 s versus baseline 0.2954 s.

This exposes a significant generalisation issue: V1 helps hard tyres and Spartans but loses to baseline overall and underperforms on Vikings and medium tyres. It should not be described as a production-accurate predictor.

The model artifact is `data/generated/ml-v1/models/v1-river.pkl` and metadata is `data/generated/ml-v1/models/v1-river.json`.

## Important Python modules

### `src/atp/generator/race_simulator.py`

- Problem: generates reproducible per-driver race updates.
- Inputs: driver configurations, session ID, lap count, seed.
- Outputs: completed-lap or retirement events.
- Flow: stable per-driver RNG, lap loop, fuel/temperature/tyre formulas, Pydantic validation.
- Verify: `uv run python -m pytest -q tests/unit/test_race_simulator.py`.
- Learn: functions, iterators, dataclasses, NumPy RNG, Pydantic validation.

### `src/atp/generator/dataset.py`

- Problem: creates 60 multi-team ML sessions.
- Inputs: session count, laps per session, seed.
- Outputs: stream of race updates.
- Flow: generates team configurations and calls the simulator.
- Verify: `uv run python -m pytest -q tests/unit/test_dataset.py`.
- Learn: generators, `yield`, default arguments, reproducible seeds.

### `src/atp/generator/export.py`

- Problem: persists lap telemetry and complete event streams.
- Inputs: iterable of race updates and output directory.
- Outputs: laps CSV and events JSONL.
- Verify: `uv run python -m pytest -q tests/unit/test_export.py`.
- Learn: CSV, JSON, pathlib, dictionaries, generators.

### `src/atp/schema.py`

- Problem: defines and validates lap telemetry contracts.
- Inputs: dictionaries or model objects.
- Outputs: validated `LapEvent` values.
- Verify: `uv run python -m pytest -q tests/unit/test_schema.py`.
- Learn: Pydantic, literals, field constraints, extra-field policies.

### `src/atp/model/split.py`

- Problem: separates sessions rather than individual laps.
- Inputs: session identifiers and train fraction.
- Outputs: disjoint train/test session sets.
- Verify: `uv run python -m pytest -q tests/unit/test_split.py`.
- Learn: sorted sets, iterable types, validation, type hints.

### `src/atp/model/features.py`

- Problem: prevents training/inference feature drift.
- Input: lap record.
- Output: V1 feature dictionary.
- Flow: extract lap number and tyre age, encode team and compound indicators.
- Verify: `uv run python -m pytest -q tests/unit/test_river_model.py`.
- Learn: mappings, booleans, float conversion, feature schemas.

### `src/atp/model/river_model.py`

- Problem: incrementally predicts lap-time residuals and supports persistence.
- Inputs: lap records.
- Outputs: predictions, residual errors, serialized model.
- Flow: calculate training baseline; learn residuals; predict without update; update only after an observed target; pickle save/load.
- Verify: tests and held-out script.
- Learn: classes, River pipelines, incremental learning, pickle, exceptions.

### `src/atp/model/validation.py`

- Problem: rejects malformed and overlapping ML data.
- Inputs: pandas DataFrame and session iterables.
- Outputs: validation or meaningful `ValueError`.
- Verify: `uv run python -m pytest -q tests/unit/test_validation.py`.
- Learn: pandas, sets, guards, exceptions.

## Operational instructions

Setup:

```bash
uv sync
```

Generate:

```bash
uv run python scripts/generate_ml_dataset.py
uv run python scripts/split_ml_dataset.py
```

Validate:

```bash
uv run python scripts/validate_dataset.py
```

Ablation:

```bash
uv run python scripts/compare_river_features.py
uv run python scripts/ablation_river_features.py
```

Held-out test:

```bash
uv run python scripts/evaluate_selected_model.py
```

Tests and lint:

```bash
uv run python -m pytest -q
uv run ruff check src scripts tests
```

## Online learning and streaming boundary

Future streaming operations must remain separated:

1. Consumer receives telemetry event.
2. Feature builder creates V1 features.
3. Model predicts lap time without update.
4. Prediction event is emitted.
5. Later, the actual lap-time event arrives.
6. Consumer calculates residual error.
7. `update_one()` receives the actual only after prediction.
8. Model state and version are persisted or checkpointed by an explicit lifecycle component.

The model is not thread-safe by default and should have one owner per model instance or explicit locking.

## Proposed event contracts

Telemetry event:

- `schema_version`
- `event_id`
- `session_id`
- `team_id`
- `driver_id`
- `lap_number`
- `tyre_compound`
- `tyre_age_laps`
- `fuel_kg`
- `track_temperature_c`
- `event_timestamp`

Prediction event:

- `prediction_event_id`
- `source_event_id`
- `model_version`
- `feature_schema_version`
- `session_id`
- `team_id`
- `predicted_lap_time_s`
- `event_timestamp`

Feedback event:

- `feedback_event_id`
- `source_event_id`
- `prediction_event_id`
- `actual_lap_time_s`
- `prediction_error_s`
- `model_version`
- `event_timestamp`

Future design decisions:

- Partition by `session_id` to keep a session ordered.
- Use `event_id` for deduplication.
- Use monotonic event sequence or lap number to detect gaps.
- Use schema registry or versioned JSON schema.
- Keep pit-stop laps out of normal-lap training until explicitly modelled.
- Decide whether model updates are synchronous, batched, or checkpointed.
- Define model ownership and concurrent-consumer update semantics.

## Serialization security

The selected model uses Python pickle. Pickle is not a safe format for untrusted files or network payloads. Only load artifacts produced and signed/controlled by the training system. Future production model formats may replace pickle without changing the pre-streaming feature contract.

## Python learning backlog

- Functions and return values: `race_simulator.py`, `features.py`.
- Dictionaries and lists: all lap processing scripts.
- Type hints and generics: `river_model.py`, `validation.py`.
- Modules and packages: `src/atp/`.
- Dataclasses: `DriverConfig`, `PitStop`.
- Classes: `RiverLapTimeModel`.
- Pydantic: `src/atp/schema.py`.
- Iterators and generators: `generate_training_sessions()`.
- Pathlib: scripts and model persistence.
- Pandas: split, ablation, and evaluation scripts.
- NumPy: RNG and floating-point calculations.
- File handling: export and JSON/CSV scripts.
- Exceptions and assertions: validation and tests.
- Logging: not yet a primary implementation pattern; improve before streaming.
- pytest: `tests/unit/`.
- Ruff: project lint and formatting.
- Feature engineering: `src/atp/model/features.py`.
- River pipelines: `src/atp/model/river_model.py`.
- Incremental learning: prediction then update.
- Serialization: pickle persistence and metadata.

## Known risks and technical debt

- V1 underperforms the baseline in the final test overall.
- Synthetic relationships are heavily structured and may overstate real generalisation.
- Pydantic validation and CSV validation are separate; unify before streaming.
- `validate_dataset.py` still targets the race-demo CSV rather than the ML splits.
- Model persistence does not provide a checksum or signed artifact.
- No structured logging or metrics export.
- No concurrency control for incremental model updates.
- No pit-stop-aware lap model.
- Some scripts contain educational comments and duplicate feature/evaluation implementations that should be consolidated.

## Exact next checkpoint

Do not implement Kafka or Redpanda yet. The next separate checkpoint is to add a telemetry event producer/consumer boundary and schema versioning around the interfaces documented above.
