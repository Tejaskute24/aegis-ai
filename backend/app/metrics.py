"""Lightweight in-process Prometheus-format metrics registry (D6)."""

from __future__ import annotations

import threading
import time
from collections import defaultdict


class MetricsRegistry:
    """Thread-safe counter and latency tracker rendered in Prometheus text format."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.requests_total: dict[tuple[str, str, int], int] = defaultdict(int)
        self.request_latency_sum: dict[str, float] = defaultdict(float)
        self.request_latency_count: dict[str, int] = defaultdict(int)
        self.llm_fallbacks_total: int = 0
        self.rate_limit_hits_total: int = 0
        self.started_at: float = time.time()

    def record_request(self, method: str, route: str, status_code: int, latency_s: float) -> None:
        with self._lock:
            self.requests_total[(method, route, status_code)] += 1
            self.request_latency_sum[route] += latency_s
            self.request_latency_count[route] += 1
            if status_code == 429:
                self.rate_limit_hits_total += 1

    def render(self, active_ws: int = 0) -> str:
        lines = [
            "# HELP aegis_requests_total Total HTTP requests handled.",
            "# TYPE aegis_requests_total counter",
        ]
        with self._lock:
            for (method, route, status), count in sorted(self.requests_total.items()):
                lines.append(
                    f'aegis_requests_total{{method="{method}",route="{route}",'
                    f'status="{status}"}} {count}'
                )
            lines.append("# HELP aegis_request_duration_seconds_sum Sum of request latencies.")
            lines.append("# TYPE aegis_request_duration_seconds_sum counter")
            for route, total in sorted(self.request_latency_sum.items()):
                lines.append(f'aegis_request_duration_seconds_sum{{route="{route}"}} {total:.6f}')
            lines.append("# HELP aegis_request_duration_seconds_count Count of timed requests.")
            lines.append("# TYPE aegis_request_duration_seconds_count counter")
            for route, count in sorted(self.request_latency_count.items()):
                lines.append(f'aegis_request_duration_seconds_count{{route="{route}"}} {count}')
            lines.append("# HELP aegis_rate_limit_hits_total Total 429 responses.")
            lines.append("# TYPE aegis_rate_limit_hits_total counter")
            lines.append(f"aegis_rate_limit_hits_total {self.rate_limit_hits_total}")
            lines.append("# HELP aegis_ws_active_connections Active WebSocket connections.")
            lines.append("# TYPE aegis_ws_active_connections gauge")
            lines.append(f"aegis_ws_active_connections {active_ws}")
            lines.append("# HELP aegis_uptime_seconds Process uptime in seconds.")
            lines.append("# TYPE aegis_uptime_seconds gauge")
            lines.append(f"aegis_uptime_seconds {time.time() - self.started_at:.2f}")
        return "\n".join(lines) + "\n"


metrics = MetricsRegistry()
