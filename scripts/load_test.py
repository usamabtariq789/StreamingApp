import argparse
import asyncio
from collections import Counter
import math
import statistics
import time
from typing import Dict, List, Optional

import httpx


DEFAULT_URL = (
    "https://clipstream-api.whitewave-f58c5dea.germanywestcentral.azurecontainerapps.io/api/videos"
)


def percentile(sorted_values: List[float], pct: float) -> float:
    """Compute linear-interpolated percentile from a sorted list."""
    if not sorted_values:
        return 0.0
    k = (len(sorted_values) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_values[int(k)]
    return sorted_values[f] * (c - k) + sorted_values[c] * (k - f)


async def run_single_request(
    client: httpx.AsyncClient,
    url: str,
    semaphore: asyncio.Semaphore,
    results: List[Dict],
) -> None:
    async with semaphore:
        start = time.perf_counter()
        try:
            res = await client.get(url, headers={"Accept-Encoding": "gzip"})
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            proc_ms: Optional[float] = None
            raw_proc = res.headers.get("X-Process-Time-Ms")
            if raw_proc is not None:
                try:
                    proc_ms = float(raw_proc)
                except ValueError:
                    proc_ms = None
            results.append(
                {
                    "ok": 200 <= res.status_code < 300,
                    "status": res.status_code,
                    "latency_ms": elapsed_ms,
                    "server_ms": proc_ms,
                    "cache": res.headers.get("X-Cache", "NONE"),
                    "encoding": res.headers.get("Content-Encoding", "none"),
                    "revision": res.headers.get("X-App-Revision", "unknown"),
                }
            )
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            results.append(
                {
                    "ok": False,
                    "status": type(exc).__name__,
                    "latency_ms": elapsed_ms,
                    "server_ms": None,
                    "cache": "NONE",
                    "encoding": "none",
                    "revision": "unknown",
                }
            )


async def run_benchmark(url: str, total_requests: int, concurrency: int) -> None:
    print(f"Target URL   : {url}")
    print(f"Requests     : {total_requests} (concurrency={concurrency})")

    timeout = httpx.Timeout(30.0)
    limits = httpx.Limits(max_connections=concurrency + 10, max_keepalive_connections=concurrency)

    async with httpx.AsyncClient(timeout=timeout, limits=limits) as client:
        # 1. Warm-up / cold-start probe
        warm_start = time.perf_counter()
        warm_res = await client.get(url, headers={"Accept-Encoding": "gzip"})
        warm_ms = (time.perf_counter() - warm_start) * 1000.0
        print(
            f"Warm-up      : HTTP {warm_res.status_code} in {warm_ms:.1f} ms "
            f"(revision={warm_res.headers.get('X-App-Revision', 'unknown')}, "
            f"X-Cache={warm_res.headers.get('X-Cache', 'NONE')})"
        )

        # 2. Concurrent benchmark
        semaphore = asyncio.Semaphore(concurrency)
        results: List[Dict] = []

        bench_start = time.perf_counter()
        tasks = [
            asyncio.create_task(run_single_request(client, url, semaphore, results))
            for _ in range(total_requests)
        ]
        await asyncio.gather(*tasks)
        total_secs = time.perf_counter() - bench_start

    ok_results = [r for r in results if r["ok"]]
    err_results = [r for r in results if not r["ok"]]
    latencies = sorted(r["latency_ms"] for r in ok_results)
    server_times = [r["server_ms"] for r in ok_results if r["server_ms"] is not None]

    cache_counts = Counter(r["cache"] for r in ok_results)
    enc_counts = Counter(r["encoding"] for r in ok_results)
    rev_counts = Counter(r["revision"] for r in ok_results)

    rps = len(results) / total_secs if total_secs > 0 else 0.0
    print("\n--- Benchmark Summary ---")
    print(f"Total Time   : {total_secs:.2f} s")
    print(f"Success      : {len(ok_results)} / {len(results)} (errors={len(err_results)})")
    print(f"Throughput   : {rps:.2f} req/sec")
    if latencies:
        print(f"Mean Latency : {statistics.mean(latencies):.2f} ms")
        print(f"p50 Latency  : {percentile(latencies, 50):.2f} ms")
        print(f"p95 Latency  : {percentile(latencies, 95):.2f} ms")
        print(f"p99 Latency  : {percentile(latencies, 99):.2f} ms")
    if server_times:
        print(f"Avg Server   : {statistics.mean(server_times):.2f} ms (X-Process-Time-Ms)")
    print(f"X-Cache      : {dict(cache_counts)}")
    print(f"Encoding     : {dict(enc_counts)}")
    print(f"Revisions    : {dict(rev_counts)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Async load tester for ClipStream API.")
    parser.add_argument("--url", default=DEFAULT_URL, help="Target HTTP GET URL")
    parser.add_argument("--requests", type=int, default=150, help="Total requests to send")
    parser.add_argument("--concurrency", type=int, default=25, help="Max concurrent requests")
    args = parser.parse_args()

    asyncio.run(run_benchmark(args.url, args.requests, args.concurrency))


if __name__ == "__main__":
    main()
