# Streaming Reliability Experiments

## Experiment 1: Producer Backpressure

Configuration:
- Restricted producer queue capacity.
- Artificially increased batching delay.

Observed results:
- 60 events submitted.
- 60 events delivered.
- 111 buffer-full occurrences.
- Zero enqueue timeouts.
- Zero failed deliveries.

Conclusion:
Bounded polling and retry handled temporary queue saturation.

This was a controlled experiment, not a throughput benchmark.

## Experiment 2: Single Broker Failure

Observed results:
- One broker unavailable.
- Cluster retained quorum.
- 60 events submitted.
- 60 events delivered.
- Zero failed deliveries.
- Cluster recovered after broker restart.

Conclusion:
The tested cluster tolerated a single broker failure.

## Experiment 3: Quorum Loss

Observed results:
- Two brokers stopped.
- 59 events submitted.
- 59 events delivered.
- One event rejected due to enqueue timeout.
- 87 buffer-full occurrences.

Conclusion:
An in-memory producer queue alone cannot guarantee event
retention during prolonged infrastructure outages.

## Experiment 4: Persistent Outbox Recovery

Observed results:
- Events persisted before publication.
- Pending events survived database reconnection.
- Duplicate insertion was prevented.
- Acknowledged events were excluded from replay.

## Experiment 5: Broker and Dispatcher Crash Recovery

Observed results:
- 60 events persisted.
- 10 events acknowledged before interruption.
- 50 events retained as pending.
- All 60 eventually marked sent.
- Independent consumption returned 61 records.
- 60 unique event IDs.
- One duplicate.
- No missing event IDs observed.

Conclusion:
The experiment demonstrated recoverable at-least-once
publishing with duplicate replay.

The exact timing of the duplicate-producing failure window
was not captured.

## Incident: Redpanda RPC Identity Mismatch

Symptoms:
- Docker containers reported healthy.
- Redpanda cluster health was degraded.
- Inconsistent broker membership views.
- RPC node identity mismatch errors.
- Producer ID allocation failures.
- Kafka message delivery timeouts.

Recovery:
- Restarted the affected surviving broker.
- Restored consistent cluster membership.
- Restored cluster health.
- Preserved existing topics and volumes.

Suspected cause:
Stale RPC connections or address resolution following
simultaneous broker restarts.

The precise root cause was not conclusively established.

## Defect: Dispatcher Acknowledgment Reporting

Original behavior:
The dispatcher counted Kafka delivery as acknowledgment
even when SQLite did not confirm the sent state.

Resolution:
Added persistent acknowledgment lookup and required
confirmed SQLite state before incrementing the dispatcher
acknowledged counter.

Regression tests verified that unresolved acknowledgments
stop subsequent dispatch and preserve pending events.

The Kafka-to-SQLite atomicity gap remains.

## Production Considerations

- Durable consumer deduplication.
- Persistent shared storage where required.
- Coordinated dispatcher ownership.
- Backlog monitoring and alerting.
- Graceful shutdown.
- Stable broker network identities.
- Controlled rolling restarts.
- Authentication and TLS.
- Infrastructure-level failure isolation.
