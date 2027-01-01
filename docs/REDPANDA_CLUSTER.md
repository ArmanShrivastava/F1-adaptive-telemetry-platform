# F1 Adaptive Telemetry Platform

An experimental motorsport telemetry platform combining distributed
event streaming, online machine learning and cloud-native infrastructure.

The project explores how racing telemetry can be processed continuously
while maintaining reliability, fault tolerance and reproducibility.

## Project Architecture

```mermaid
flowchart LR
    A[Race Simulator] --> B[Telemetry Producer]
    B --> C[Redpanda Cluster]
    C --> D[River ML Consumers]
    D --> E[Model Checkpoints]
    D --> F[Predictions]
    F --> G[Monitoring]
```

The diagram represents the target architecture.
Streaming application integration is under development.

## Technology Stack

| Layer | Technology | Status |
|-------|------------|--------|
| Language | Python | Implemented |
| Data validation | Pydantic | Implemented |
| Data processing | Pandas, NumPy | Implemented |
| Online ML | River | Offline evaluation completed |
| Event streaming | Redpanda | Infrastructure validated |
| Containers | Docker Compose | Implemented |
| Database | PostgreSQL | Planned |
| Experiment tracking | MLflow | Planned |
| Orchestration | Kubernetes | Planned |
| Autoscaling | KEDA | Planned |
| Observability | Prometheus, Grafana | Planned |
| Infrastructure | Terraform, Azure | Planned |

## Current Milestones

- [x] Deterministic race simulation
- [x] Validated telemetry schemas
- [x] CSV and JSONL export
- [x] Reproducible synthetic datasets
- [x] Session-level dataset splitting
- [x] Baseline model evaluation
- [x] River feature comparison
- [x] Single-broker Redpanda deployment
- [x] Consumer group and offset experiments
- [x] Historical event replay
- [x] Three-broker Redpanda deployment
- [x] Broker failure and recovery testing
- [x] Quorum loss and recovery testing
- [ ] Streaming producer implementation
- [ ] Stateful ML consumer implementation
- [ ] Durable model recovery
- [ ] Kubernetes deployment
- [ ] Observability and autoscaling
- [ ] Real-world telemetry validation

## Machine Learning Experiments

Synthetic dataset containing 60 racing sessions, three teams
and 3,600 completed laps.

| Metric | Value |
|--------|-------|
| Total sessions | 60 |
| Total laps | 3,600 |
| Pit stops | 180 |
| Training sessions | 48 |
| Held-out test sessions | 12 |
| Fit sessions | 38 |
| Validation sessions | 10 |

### Validation Results

| Model | MAE |
|-------|-----|
| Constant baseline | 0.2756 s |
| River V1 | 0.2434 s |
| River V2 | 0.2512 s |

River V1 achieved approximately 11.7% lower validation MAE
than the constant baseline.

In a separate held-out test evaluation, River V1 achieved
0.2611 s MAE compared with 0.2596 s for the constant baseline.

These results are based on synthetic telemetry.
Generalization to real racing conditions remains unverified.

## Streaming Infrastructure

The multi-broker deployment includes:

- Three Redpanda brokers
- Three telemetry partitions
- Replication factor of three
- Dedicated persistent volumes
- Redpanda Console
- Broker failure and quorum recovery experiments

See the [Redpanda cluster documentation](docs/REDPANDA_CLUSTER.md).

## Repository Structure

```text
src/atp/
    generator/       Race simulation and telemetry generation
    model/           Machine learning and evaluation
    api/             Planned API endpoints
    worker/          Planned streaming consumers
    db/              Planned database integration

scripts/             Development and evaluation scripts
tests/               Automated tests
deploy/              Deployment configurations
gpu/                 GPU infrastructure experiments
ml/                  MLOps pipelines
infrastructure/      Cloud infrastructure
observability/       Monitoring and alerting
docs/                Architecture and operational documentation
.github/workflows/   CI/CD automation
```

## Getting Started

### Install dependencies

```bash
uv sync
```

### Run quality checks

```bash
uv run python -m pytest -q
uv run ruff check src scripts tests
uv run mypy src
```

### Generate synthetic telemetry

```bash
uv run python scripts/generate_ml_dataset.py
uv run python scripts/split_ml_dataset.py
```

### Start the Redpanda cluster

```bash
cd deploy/compose/redpanda-cluster

docker compose up -d

docker compose exec redpanda-0 rpk cluster health
```

Console: http://localhost:8081

## Documentation

- [Pre-streaming handover](docs/PRE_STREAMING_HANDOVER.md)
- [Redpanda cluster and failure experiments](docs/REDPANDA_CLUSTER.md)

## Project Status

Under active development.

This is an independent educational and engineering project using
synthetic motorsport telemetry. It is not affiliated with Formula 1
or any racing team.