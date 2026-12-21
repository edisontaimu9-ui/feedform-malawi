"""Performance and load check against a running API (standard library only).

WARNING: it creates PERF records. Run it only against a throwaway database.
    LOAD_USER=perf.admin LOAD_PASSWORD=... python perf/load_test.py --url http://127.0.0.1:8000
Exits 1 if any request fails or a p95 time is over its budget.
"""

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
from urllib.parse import urlparse

args = argparse.ArgumentParser()
args.add_argument("--url", default="http://127.0.0.1:8000")
args.add_argument("--ingredients", type=int, default=200)
args.add_argument("--users", type=int, default=10)
args = args.parse_args()
if urlparse(args.url).hostname not in ("127.0.0.1", "localhost"):
    sys.exit("Refused: this writes test data, so only a local throwaway server is allowed.")

opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))


def call(method, path, body=None):
    req = urllib.request.Request(
        f"{args.url}/api/v1{path}",
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "X-FeedForm-Client": "1"},
        method=method,
    )
    with opener.open(req, timeout=60) as response:
        raw = response.read()
        kind = response.headers.get_content_type()
    return json.loads(raw) if raw and kind == "application/json" else raw


failed = []


def measure(label, budget_ms, request, times=30, users=1):
    def one(_):
        start = time.perf_counter()
        try:
            request()
            ok = True
        except (urllib.error.URLError, TimeoutError, OSError):
            ok = False
        return (time.perf_counter() - start) * 1000, ok

    began = time.perf_counter()
    with ThreadPoolExecutor(users) as pool:
        results = list(pool.map(one, range(times)))
    elapsed = time.perf_counter() - began
    ms = sorted(r[0] for r in results)
    errors = sum(not r[1] for r in results)
    p50, p95 = ms[len(ms) // 2], ms[max(0, int(len(ms) * 0.95) - 1)]
    good = not errors and p95 <= budget_ms
    if not good:
        failed.append(label)
    print(
        f"{label:34} p50 {p50:7.0f} ms  p95 {p95:7.0f} ms  {times / elapsed:6.1f}/s  "
        f"errors {errors}  {'ok' if good else 'OVER ' + str(budget_ms)}"
    )


call(
    "POST",
    "/auth/login",
    {"username": os.environ["LOAD_USER"], "password": os.environ["LOAD_PASSWORD"]},
)

random.seed(1)
run = str(int(time.time()))
source = call("POST", "/data-sources", {"source_type": "user_estimate", "title": f"PERF {run}"})
supplier = call("POST", "/suppliers", {"name": f"PERF {run}"})
category = call("GET", "/ingredient-categories")[0]["id"]
ids = []
print(f"Seeding {args.ingredients} invented ingredients...")
for n in range(args.ingredients):
    made = call("POST", "/ingredients", {"name": f"PERF {run} {n:04}", "category_id": category})
    ids.append(made["id"])
    energy = n % 2 == 0
    for code, value in (
        ("cp", random.uniform(7, 12) if energy else random.uniform(30, 55)),
        ("me_poultry", random.uniform(3000, 3400) if energy else random.uniform(1800, 2600)),
    ):
        call(
            "POST",
            f"/ingredients/{made['id']}/nutrient-values",
            {"nutrient_code": code, "value": round(value, 2), "data_source_id": source["id"]},
        )
    call(
        "POST",
        f"/ingredients/{made['id']}/prices",
        {
            "supplier_id": supplier["id"],
            "price_per_kg": random.randint(300, 2000),
            "currency_code": "MWK",
            "effective_from": "2026-01-01",
        },
    )


def optimise(count):
    return call(
        "POST",
        "/optimisations",
        {
            "ingredients": [{"ingredient_id": i} for i in ids[:count]],
            "batch_kg": 1000,
            "targets": {"cp": {"minimum": 20}, "me_poultry": {"minimum": 2800}},
        },
    )


first = optimise(20)
status = first["result"]["status"]
if status != "optimal":
    sys.exit(f"Seed data did not give an optimal mix: {status}")
saved = call("POST", f"/optimisations/{first['id']}/save", {"name": f"PERF {run}"})
fid = saved.get("formulation_id") or saved["id"]

measure("list ingredients", 500, lambda: call("GET", "/ingredients?page_size=100"))
measure("one ingredient", 300, lambda: call("GET", f"/ingredients/{ids[0]}"))
for size in (20, 50, 100):
    measure(f"optimise {size} ingredients", 3000, lambda size=size: optimise(size), times=10)
measure("report", 1000, lambda: call("GET", f"/formulations/{fid}/report"))
measure("report PDF", 3000, lambda: call("GET", f"/formulations/{fid}/report.pdf"), times=10)
users = args.users
measure(
    f"list, {users} at once",
    2000,
    lambda: call("GET", "/ingredients?page_size=100"),
    times=users * 10,
    users=users,
)
measure(f"optimise 20, {users} at once", 5000, lambda: optimise(20), times=users * 3, users=users)

print("FAILED: " + ", ".join(failed) if failed else "All within budget.")
sys.exit(1 if failed else 0)
