# Streaming Alerts (PromQL)

Date: 2026-03-13
Scope: Avro/Kafka publisher reliability, DLQ growth, replay health

## Assumptions

- Backend exposes metrics at `GET /metrics`.
- Prometheus scrapes backend target with job label `job="ratexai-backend"`.
- Alertmanager routes alerts by `severity` label.

## Recommended alert rules

```yaml
groups:
  - name: ratexai_streaming_alerts
    rules:
      - alert: AvroPublishFailuresHigh
        expr: increase(avro_publish_failure_total{job="ratexai-backend"}[5m]) > 0
        for: 2m
        labels:
          severity: critical
          team: backend
        annotations:
          summary: "Avro publish failures detected"
          description: "avro_publish_failure_total increased in the last 5m. Check Kafka/Schema Registry health and DLQ volume."

      - alert: AvroPublishRetrySpike
        expr: increase(avro_publish_retry_total{job="ratexai-backend"}[10m]) > 50
        for: 5m
        labels:
          severity: warning
          team: backend
        annotations:
          summary: "Avro publish retries spiking"
          description: "High retry volume indicates intermittent broker/registry/network instability."

      - alert: AvroDeliveryFailures
        expr: increase(avro_publish_delivery_failed_total{job="ratexai-backend"}[10m]) > 0
        for: 2m
        labels:
          severity: critical
          team: backend
        annotations:
          summary: "Kafka delivery callback failures"
          description: "Producer delivery callback reported errors. Data loss risk if retries also failing."

      - alert: AvroDLQGrowth
        expr: increase(avro_dlq_published_total{job="ratexai-backend"}[15m]) > 0
        for: 5m
        labels:
          severity: critical
          team: backend
        annotations:
          summary: "Events are being sent to DLQ"
          description: "DLQ count increased in 15m. Investigate root cause and run controlled replay."

      - alert: AvroSuccessRateDrop
        expr: |
          (
            sum(rate(avro_publish_success_total{job="ratexai-backend"}[15m]))
            /
            clamp_min(
              sum(rate(avro_publish_success_total{job="ratexai-backend"}[15m]))
              + sum(rate(avro_publish_failure_total{job="ratexai-backend"}[15m])),
              0.0001
            )
          ) < 0.995
        for: 10m
        labels:
          severity: warning
          team: backend
        annotations:
          summary: "Avro publish success rate below 99.5%"
          description: "Sustained success-rate drop over 15m window."

      - alert: AvroPublishFreshnessStale
        expr: |
          time() - max by (topic) (avro_publish_last_success_unixtime{job="ratexai-backend"}) > 300
        for: 5m
        labels:
          severity: critical
          team: backend
        annotations:
          summary: "Streaming freshness stale (>5m)"
          description: "No successful Avro publish for topic {{ $labels.topic }} in the last 5 minutes."

      - alert: AvroPublishLagHigh
        expr: max by (topic) (avro_publish_event_lag_ms{job="ratexai-backend"}) > 120000
        for: 10m
        labels:
          severity: warning
          team: backend
        annotations:
          summary: "Avro publish lag high (>120s)"
          description: "Event publish lag is elevated for topic {{ $labels.topic }}."
```

## Optional SLO recording rules

```yaml
groups:
  - name: ratexai_streaming_slo
    rules:
      - record: ratexai:avro_publish_success_rate_15m
        expr: |
          (
            sum(rate(avro_publish_success_total{job="ratexai-backend"}[15m]))
            /
            clamp_min(
              sum(rate(avro_publish_success_total{job="ratexai-backend"}[15m]))
              + sum(rate(avro_publish_failure_total{job="ratexai-backend"}[15m])),
              0.0001
            )
          )

      - record: ratexai:avro_dlq_rate_15m
        expr: sum(rate(avro_dlq_published_total{job="ratexai-backend"}[15m]))
```

## Spark decode failures

- Current Spark job emits decode failures as log metric lines:
  - `spark_avro_decode_failure_total <count>`
- This is best alerted through log pipeline (Loki/ELK) unless you add a dedicated Spark Prometheus exporter metric.
- If you expose it as Prometheus metric later, add:

```yaml
- alert: SparkAvroDecodeFailures
  expr: increase(spark_avro_decode_failure_total[10m]) > 0
  for: 5m
  labels:
    severity: warning
  annotations:
    summary: "Spark Avro decode failures detected"
```
