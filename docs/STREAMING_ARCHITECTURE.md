# F1 Adaptive Telemetry Platform
## Streaming Architecture — Phase 6

## Overview

The platform implements a persistent telemetry publishing
pipeline using Python, SQLite and a three-broker Redpanda
cluster.

## Data Flow

Race Simulator
  -> StreamingEvent validation
  -> Persistent SQLite Outbox
  -> Outbox Dispatcher
  -> Kafka Producer
  -> Redpanda Cluster
  -> Future Consumer and ML Processing

## Event Contracts

- Versioned Pydantic event envelopes.
- Stable event identities.
- Session, team and driver validation.
- JSON serialization.
- Partition key: session_id:team_id:driver_id.
- Per-partition ordering, not global ordering.

## Kafka Producer

- Configurable bootstrap servers.
- Environment-based configuration.
- Idempotent producer enabled.
- acks=all.
- LZ4 compression.
- Asynchronous delivery callbacks.
- Bounded enqueue retries.
- Backpressure handling.
- Delivery and failure counters.

## Persistent Outbox

- SQLite WAL journal mode.
- FULL synchronous mode.
- Unique event IDs.
- Pending and sent states.
- Transactional status updates.
- Insertion-order replay.
- Persistence across connection restarts.
- Persistent acknowledgment lookup.

## Dispatcher

- Sequential event dispatch.
- Stops on enqueue timeout.
- Stops on delivery failure.
- Stops on incomplete flush.
- Stops when persistent acknowledgment is unconfirmed.
- Separates broker delivery from SQLite acknowledgment.
- Preserves pending events for future replay.

## Delivery Semantics

The implementation provides an at-least-once publishing
design for persisted events under recoverable failures,
provided replay continues and storage remains available.

Kafka producer idempotence does not eliminate duplicates
caused by application-level replay across producer sessions.

A crash between Kafka acceptance and SQLite acknowledgment
can cause duplicate delivery.

Consumer-side durable deduplication is planned for Phase 7.

## Reliability Limitations

- Single-owner SQLite outbox.
- No distributed dispatcher coordination.
- No automatic background retry service.
- Sequential dispatch limits throughput.
- Conflicting duplicate event IDs retain the original payload.
- Local storage does not protect against host failure.
- Development Redpanda configuration is not production-grade.
- No exactly-once end-to-end guarantee.
- No global ordering across Kafka partitions.

## Validation

Phase 6.11.6 results:

- 108 regression tests passed.
- 68 dedicated streaming test cases.
- 150 streaming statements covered.
- 100% streaming line coverage.
- Scoped Ruff checks passed.
- Streaming mypy checks passed.

Unit tests use deterministic producer mocks and real
temporary SQLite databases.

Line coverage does not establish complete failure coverage
or production readiness.

## Next Phase

Phase 7 introduces Kafka consumers, offset management,
durable deduplication, failure recovery and real-time
machine learning processing.
