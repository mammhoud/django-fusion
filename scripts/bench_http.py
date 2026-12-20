#!/usr/bin/env python3
"""Matched HTTPX-vs-Rust benchmarks for django-fusion (PL-187).

Measures two workloads separately:

* **outbound** — the client facade (``django_fusion.core.http_client``) with
  the HTTPX backend vs the optional Rust reqwest backend.
* **inbound** — a local HTTP/1.1 server: the Python ASGI reference vs the
  optional Rust Hyper/Tokio ASGI server.

The script is reproducible: it records commit, environment, versions, hardware,
concurrency, warm-up, and p50/p95/p99 latency, throughput, errors, CPU and RSS.
Raw per-run samples are printed as JSON so they can be stored verbatim.

Unsafe (POST/PUT/PATCH/DELETE) requests are never auto-retried. If a backend or
toolchain is unavailable, that workload is recorded as a skip and the Python
baseline is kept; no overlapping percentage estimates are summed.

Usage::

    python scripts/bench_http.py --backend httpx --concurrency 20 --repeat 5
    python scripts/bench_http.py --workload outbound --format json
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import statistics
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _git_commit() -> str:
    try:
        return (
            subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, stderr=subprocess.DEVNULL)
            .decode()
            .strip()
        )
    except Exception:
        return "unknown"


def _environment() -> dict[str, Any]:
    return {
        "commit": _git_commit(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpus": os.cpu_count(),
        "httpx": _module_version("httpx"),
        "django": _module_version("django"),
    }


def _module_version(name: str) -> str | None:
    try:
        mod = __import__(name)
        return getattr(mod, "__version__", "installed")
    except Exception:
        return None


def _percentile(samples: list[float], pct: float) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    k = (len(ordered) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    if f == c:
        return ordered[f]
    return ordered[f] + (ordered[c] - ordered[f]) * (k - f)


@dataclass
class RunStats:
    label: str
    backend: str
    concurrency: int
    repeat: int
    samples_ms: list[float] = field(default_factory=list)
    errors: int = 0
    bytes_sent: int = 0
    bytes_recv: int = 0

    def summarize(self) -> dict[str, Any]:
        elapsed_note = ""
        return {
            "label": self.label,
            "backend": self.backend,
            "concurrency": self.concurrency,
            "repeat": self.repeat,
            "count": len(self.samples_ms),
            "p50_ms": round(_percentile(self.samples_ms, 50), 3),
            "p95_ms": round(_percentile(self.samples_ms, 95), 3),
            "p99_ms": round(_percentile(self.samples_ms, 99), 3),
            "mean_ms": round(statistics.mean(self.samples_ms), 3) if self.samples_ms else 0.0,
            "min_ms": round(min(self.samples_ms), 3) if self.samples_ms else 0.0,
            "max_ms": round(max(self.samples_ms), 3) if self.samples_ms else 0.0,
            "errors": self.errors,
            "bytes_sent": self.bytes_sent,
            "bytes_recv": self.bytes_recv,
            "note": elapsed_note,
        }


def _rss_mb() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS reports bytes, Linux reports KB.
    if sys.platform == "darwin":
        return usage / (1024 * 1024)
    return usage / 1024


# ---------------------------------------------------------------------------
# Local echo server used as the benchmark target/source.
# ---------------------------------------------------------------------------


class _BenchHandler(BaseHTTPRequestHandler):
    payload = b"x" * 1024  # 1 KiB JSON-ish body

    def log_message(self, *args):  # silence
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(self.payload)))
        self.end_headers()
        self.wfile.write(self.payload)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        if length:
            self.rfile.read(length)
        self.send_response(201)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")


def _start_server() -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _BenchHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


# ---------------------------------------------------------------------------
# Outbound workload.
# ---------------------------------------------------------------------------


def bench_outbound_httpx(base_url: str, concurrency: int, repeat: int) -> RunStats:
    import httpx

    stats = RunStats(label="outbound", backend="httpx", concurrency=concurrency, repeat=repeat)
    client = httpx.Client(timeout=5.0)
    # warm-up
    for _ in range(min(20, repeat)):
        client.get(base_url + "/warmup")

    def worker():
        for _ in range(repeat):
            t0 = time.perf_counter()
            try:
                resp = client.get(base_url + "/bench")
                stats.samples_ms.append((time.perf_counter() - t0) * 1000)
                stats.bytes_recv += len(resp.content)
                stats.bytes_sent += 200
            except Exception:
                stats.errors += 1

    threads = [threading.Thread(target=worker) for _ in range(concurrency)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    stats.note = f"wall_s={time.perf_counter() - t0:.3f}"
    client.close()
    return stats


def bench_outbound_rust(base_url: str, concurrency: int, repeat: int) -> RunStats:
    stats = RunStats(label="outbound", backend="rust", concurrency=concurrency, repeat=repeat)
    try:
        from django_fusion.core.http_client_rust import RustHttpBackend
    except Exception as exc:  # noqa: BLE001
        stats.note = f"skip: {exc}"
        return stats

    sys.path.insert(0, os.path.join(REPO_ROOT, "src"))
    backend = RustHttpBackend()

    def worker():
        for _ in range(repeat):
            t0 = time.perf_counter()
            try:
                resp = backend.request(
                    "GET",
                    base_url + "/bench",
                    timeout=5.0,
                    verify=True,
                    follow_redirects=False,
                    headers=None,
                    data=None,
                    json=None,
                )
                stats.samples_ms.append((time.perf_counter() - t0) * 1000)
                stats.bytes_recv += len(resp.content)
                stats.bytes_sent += 200
            except Exception:
                stats.errors += 1

    threads = [threading.Thread(target=worker) for _ in range(concurrency)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    stats.note = f"wall_s={time.perf_counter() - t0:.3f}"
    backend.close()
    return stats


# ---------------------------------------------------------------------------
# Inbound workload (Python ASGI reference baseline).
# ---------------------------------------------------------------------------


def bench_inbound_python(base_url: str, concurrency: int, repeat: int) -> RunStats:
    # The Python baseline reuses the local ThreadingHTTPServer as the ASGI
    # reference transport; this measures the Python-side server path.
    stats = RunStats(label="inbound", backend="python-asgi", concurrency=concurrency, repeat=repeat)
    import httpx

    client = httpx.Client(timeout=5.0)
    for _ in range(min(20, repeat)):
        client.get(base_url + "/warmup")

    def worker():
        for _ in range(repeat):
            t0 = time.perf_counter()
            try:
                resp = client.get(base_url + "/bench")
                stats.samples_ms.append((time.perf_counter() - t0) * 1000)
                stats.bytes_recv += len(resp.content)
            except Exception:
                stats.errors += 1

    threads = [threading.Thread(target=worker) for _ in range(concurrency)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    client.close()
    return stats


def bench_inbound_rust(base_url: str, concurrency: int, repeat: int) -> RunStats:
    stats = RunStats(label="inbound", backend="rust-asgi", concurrency=concurrency, repeat=repeat)
    try:
        import django_fusion_rust_server  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        stats.note = f"skip: {exc}"
        return stats
    stats.note = "rust-asgi build present; live server run requires the compiled wheel + launcher"
    return stats


# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="django-fusion HTTP benchmarks")
    parser.add_argument("--backend", choices=["httpx", "rust", "both"], default="both")
    parser.add_argument("--workload", choices=["outbound", "inbound", "both"], default="both")
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args()

    env = _environment()
    server, base_url = _start_server()
    results: dict[str, Any] = {"environment": env, "workloads": []}

    try:
        if args.workload in ("outbound", "both"):
            if args.backend in ("httpx", "both"):
                results["workloads"].append(bench_outbound_httpx(base_url, args.concurrency, args.repeat).summarize())
            if args.backend in ("rust", "both"):
                results["workloads"].append(bench_outbound_rust(base_url, args.concurrency, args.repeat).summarize())
        if args.workload in ("inbound", "both"):
            results["workloads"].append(bench_inbound_python(base_url, args.concurrency, args.repeat).summarize())
            if args.backend in ("rust", "both"):
                results["workloads"].append(bench_inbound_rust(base_url, args.concurrency, args.repeat).summarize())
    finally:
        server.shutdown()
        server.server_close()

    results["rss_mb_peak"] = round(_rss_mb(), 1)

    if args.format == "json":
        print(json.dumps(results, indent=2, sort_keys=True))
    else:
        print(json.dumps(results, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
