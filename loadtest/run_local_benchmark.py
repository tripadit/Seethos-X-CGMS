#!/usr/bin/env python3
"""
CGMS Local Concurrency Benchmark Runner (100 Concurrent Requests)
Label: REAL-LOCAL
Measures concurrency, p50/p95 latency, and error rate against running server.
"""

import sys
import time
import statistics
import concurrent.futures
import requests

TARGET_BASE_URL = "http://127.0.0.1:8000"
TOTAL_REQUESTS = 100
CONCURRENCY = 20

ENDPOINTS = [
    "/api/v1/masterdata/categories/",
    "/api/v1/masterdata/wards/",
    "/api/v1/config-status/",
    "/health/",
]

def make_request(request_id: int) -> dict:
    endpoint = ENDPOINTS[request_id % len(ENDPOINTS)]
    url = f"{TARGET_BASE_URL}{endpoint}"
    start = time.perf_counter()
    try:
        resp = requests.get(url, timeout=10)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return {
            'id': request_id,
            'url': endpoint,
            'status': resp.status_code,
            'success': 200 <= resp.status_code < 400,
            'elapsed_ms': elapsed_ms,
            'error': None
        }
    except Exception as e:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return {
            'id': request_id,
            'url': endpoint,
            'status': 0,
            'success': False,
            'elapsed_ms': elapsed_ms,
            'error': str(e)
        }

def run_benchmark():
    print("=================================================================")
    print("  CGMS Concurrency Benchmark (Label: REAL-LOCAL)                 ")
    print(f"  Target: {TARGET_BASE_URL} | Total Requests: {TOTAL_REQUESTS} | Concurrency: {CONCURRENCY}")
    print("=================================================================")

    # Safety Guard Check: Must be cgms_loadtest and sms_mock=True
    try:
        cfg_resp = requests.get(f"{TARGET_BASE_URL}/api/v1/config-status/", timeout=5)
        if cfg_resp.status_code != 200:
            print(f"[SAFETY GUARD REFUSAL] Cannot reach /api/v1/config-status/ (status: {cfg_resp.status_code}). Aborting.")
            sys.exit(1)
        cfg = cfg_resp.json()
        if cfg.get("db_name") != "cgms_loadtest":
            print(f"[SAFETY GUARD REFUSAL] Target server database is '{cfg.get('db_name')}'. Load tests MUST only run against 'cgms_loadtest'! Aborting.")
            sys.exit(1)
        if not cfg.get("sms_mock"):
            print(f"[SAFETY GUARD REFUSAL] Target server reports sms_mock={cfg.get('sms_mock')}. Load tests MUST run with sms_mock=true! Aborting.")
            sys.exit(1)
        print(f"[SAFETY GUARD PASS] Server verified on database '{cfg.get('db_name')}' with sms_mock={cfg.get('sms_mock')}.\n")
    except Exception as e:
        print(f"[SAFETY GUARD REFUSAL] Safety guard check failed: {e}. Aborting.")
        sys.exit(1)

    start_total = time.perf_counter()
    results = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=CONCURRENCY) as executor:
        futures = [executor.submit(make_request, i) for i in range(TOTAL_REQUESTS)]
        for future in concurrent.futures.as_completed(futures):
            results.append(future.result())

    total_duration = time.perf_counter() - start_total

    successes = [r for r in results if r['success']]
    failures = [r for r in results if not r['success']]
    latencies = [r['elapsed_ms'] for r in results]

    latencies.sort()
    p50 = statistics.median(latencies)
    p90 = latencies[int(len(latencies) * 0.90)]
    p95 = latencies[int(len(latencies) * 0.95)]
    p99 = latencies[int(len(latencies) * 0.99)]
    avg_lat = statistics.mean(latencies)
    min_lat = min(latencies)
    max_lat = max(latencies)
    error_rate = (len(failures) / TOTAL_REQUESTS) * 100.0
    rps = TOTAL_REQUESTS / total_duration

    print("\n[REAL-LOCAL Benchmark Results]")
    print(f"  - Total Requests:      {TOTAL_REQUESTS}")
    print(f"  - Successful Requests: {len(successes)}")
    print(f"  - Failed Requests:     {len(failures)}")
    print(f"  - Error Rate:          {error_rate:.2f}%")
    print(f"  - Total Test Duration: {total_duration:.2f} seconds")
    print(f"  - Throughput (RPS):    {rps:.1f} req/sec")
    print("\n[Latency Distribution (ms)]")
    print(f"  - Min:                 {min_lat:.2f} ms")
    print(f"  - Average:             {avg_lat:.2f} ms")
    print(f"  - p50 (Median):        {p50:.2f} ms")
    print(f"  - p90:                 {p90:.2f} ms")
    print(f"  - p95:                 {p95:.2f} ms")
    print(f"  - p99:                 {p99:.2f} ms")
    print(f"  - Max:                 {max_lat:.2f} ms")
    print("=================================================================\n")

    if failures:
        print("[!] Sample Failures:")
        for f in failures[:5]:
            print(f"    - Endpoint: {f['url']}, Status: {f['status']}, Error: {f['error']}")

    return {
        'total': TOTAL_REQUESTS,
        'successes': len(successes),
        'failures': len(failures),
        'error_rate': error_rate,
        'p50': p50,
        'p95': p95,
        'rps': rps
    }

if __name__ == '__main__':
    run_benchmark()
