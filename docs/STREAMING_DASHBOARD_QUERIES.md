# Streaming Dashboard Queries (PromQL)

Date: 2026-03-13
Scope: freshness, lag, retries, DLQ and replay health

## Publish throughput

```promql
sum(rate(avro_publish_success_total{job="ratexai-backend"}[5m]))
```

## Publish failure rate

```promql
sum(rate(avro_publish_failure_total{job="ratexai-backend"}[5m]))
```

## Retry rate

```promql
sum(rate(avro_publish_retry_total{job="ratexai-backend"}[5m]))
```

## DLQ publish rate

```promql
sum(rate(avro_dlq_published_total{job="ratexai-backend"}[5m]))
```

## Last successful publish timestamp (per topic)

```promql
max by (topic) (avro_publish_last_success_unixtime{job="ratexai-backend"})
```

## Freshness age seconds (now - last success)

```promql
time() - max by (topic) (avro_publish_last_success_unixtime{job="ratexai-backend"})
```

## Publish event lag ms (per topic)

```promql
max by (topic) (avro_publish_event_lag_ms{job="ratexai-backend"})
```

## End-to-end success ratio (15m)

```promql
(
  sum(rate(avro_publish_success_total{job="ratexai-backend"}[15m]))
  /
  clamp_min(
    sum(rate(avro_publish_success_total{job="ratexai-backend"}[15m]))
    + sum(rate(avro_publish_failure_total{job="ratexai-backend"}[15m])),
    0.0001
  )
)
```

## DLQ replay throughput (from script output ingested by log metrics)

```promql
sum(rate(avro_dlq_replay_records_replayed_total[5m]))
```

## DLQ replay failure ratio

```promql
(
  sum(rate(avro_dlq_replay_records_failed_total[15m]))
  /
  clamp_min(sum(rate(avro_dlq_replay_records_seen_total[15m])), 0.0001)
)
```
