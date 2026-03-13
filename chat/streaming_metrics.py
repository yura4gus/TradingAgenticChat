"""Lightweight Prometheus-style counters for streaming pipeline observability."""

from __future__ import annotations

from collections import defaultdict
from threading import Lock

_lock = Lock()
_counters: dict[tuple[str, tuple[tuple[str, str], ...]], int] = defaultdict(int)


def inc_counter(name: str, value: int = 1, **labels: str) -> None:
    if value <= 0:
        return
    normalized = tuple(sorted((str(k), str(v)) for k, v in labels.items()))
    key = (name, normalized)
    with _lock:
        _counters[key] += int(value)


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def render_prometheus() -> str:
    lines: list[str] = []
    with _lock:
        items = sorted(_counters.items(), key=lambda x: (x[0][0], x[0][1]))

    seen_types: set[str] = set()
    for (metric_name, labels), metric_value in items:
        if metric_name not in seen_types:
            lines.append(f"# TYPE {metric_name} counter")
            seen_types.add(metric_name)
        if labels:
            label_str = ",".join(f'{k}="{_escape(v)}"' for k, v in labels)
            lines.append(f"{metric_name}{{{label_str}}} {metric_value}")
        else:
            lines.append(f"{metric_name} {metric_value}")

    return "\n".join(lines) + ("\n" if lines else "")
