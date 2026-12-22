"""Measure journal-acknowledged updates against a fresh authenticated MongoDB."""
import argparse
from itertools import groupby
import json
import math
import os
from pathlib import Path
import platform
import statistics
import time

import numpy as np
import psutil
import pymongo
from pymongo.errors import OperationFailure, WriteError

from .database import journaled, reset_slots, restore, second, writer
from .lab import local_lab
from .model import Bay, POLICIES, availability, readings
from .simulate import simulate, write_csv


def percentile(values, fraction):
    return sorted(values)[math.ceil(len(values) * fraction) - 1] if values else None


def check(condition, description):
    if not condition:
        raise RuntimeError(description)
    return description


def integrity(db, gateway, display):
    reset_slots(db, 1)
    col = journaled(gateway)
    observe = lambda: display.parking_slots.find_one({"_id": 1})
    bay = Bay()
    save = writer(col, 1)
    passed = []
    bay.accept("adaptive", 0, False, save)
    before = observe()
    for name, collection, error in [("schema rejected malformed occupancy", col, 121),
                                    ("display role denied update", display.parking_slots, 13)]:
        try:
            collection.update_one({"_id": 1}, {"$set": {"occupied": "broken"}})
        except (OperationFailure, WriteError) as exc:
            passed.append(check(exc.code == error and observe() == before, name))
        else:
            raise RuntimeError(name + " failed")
    bay.accept("adaptive", 4, False, save)
    for seq in (4, 2):
        passed.append(check(bay.accept("adaptive", seq, True, save) == "stale" and observe() == before,
                            f"rejected conflicting sequence {seq} after suppressed reading"))
    resumed = restore(observe())
    # Source pauses delivery and supplies its newest snapshot beyond the old high-water mark.
    resumed.accept("adaptive", 5, False, save, snapshot=True)
    passed.append(check(resumed.accept("adaptive", 3, True, save) == "stale"
                        and observe()["lastAcceptedSequence"] == 5, "restart snapshot fences old input"))
    resumed.accept("adaptive", 7, True, save)
    snapshot = observe()
    save(5, 7, True, 7)
    passed.append(check(observe() == snapshot, "exact retry reconciled after a lost acknowledgement"))
    try:
        save(5, 8, False, 8)
    except RuntimeError:
        passed.append(check(observe() == snapshot, "stale database writer rejected by sequence guard"))
    else:
        raise RuntimeError("stale writer accepted")
    resumed.accept("adaptive", 8, False, save)
    doc = observe()
    state = lambda t: availability(doc["occupied"], doc["lastAcceptedSequence"], second(doc["lastChangedAt"]), t)
    passed.append(check([state(t) for t in (18, 19, 45)] == ["free", "unknown", "unknown"],
                        "expired vacancy withdrawn throughout an outage"))
    return passed


def cpu_seconds(process):
    times = process.cpu_times()
    return times.user + times.system


def run(db, gateway, display, server, slots, duration, probability, policy, repeat, order):
    reset_slots(db, slots)
    col = journaled(gateway)
    bays = [Bay() for _ in range(slots)]
    writers = [writer(col, i + 1) for i in range(slots)]
    latency, transitions, queries = [], [], []
    # Record real modified_count from every driver reply without timing an extra read.
    modified = 0

    def tracked(i):
        def persist(*args):
            nonlocal modified
            modified += writers[i](*args)
        return persist

    saves = [tracked(i) for i in range(slots)]
    trace = list(readings(slots, duration, probability))
    col.find_one({"_id": 1})
    display.parking_slots.find_one({"_id": 1})
    cpu = cpu_seconds(server)
    start = time.perf_counter()
    for t, truth in trace:
        for i, value in enumerate(truth):
            received = time.perf_counter_ns()
            result = bays[i].accept(policy, t, bool(value), saves[i])
            if result != "suppressed":
                ms = (time.perf_counter_ns() - received) / 1e6
                latency.append(ms)
                if result == "transition":
                    transitions.append(ms)
    elapsed = time.perf_counter() - start
    cpu_pct = 100 * (cpu_seconds(server) - cpu) / elapsed
    for i, bay in enumerate(bays):
        started = time.perf_counter_ns()
        doc = display.parking_slots.find_one({"_id": i + 1})
        queries.append((time.perf_counter_ns() - started) / 1e6)
        if (doc["occupied"] != bool(truth[i]) or doc["lastAcceptedSequence"] != bay.confirmed
                or second(doc["lastConfirmedAt"]) != bay.confirmed or second(doc["lastChangedAt"]) != bay.changed):
            raise RuntimeError(f"Final record disagrees for slot {i + 1}")
    expected = simulate(slots, duration, probability, policy)
    check(len(latency) == modified == expected["requests"], "write counts reconciled")
    check(len(transitions) == expected["transitions"], "transition counts reconciled")
    return dict(slots=slots, seconds=duration, probability=probability, policy=policy, repeat=repeat,
                position=order, events=slots * duration, requests=len(latency), modified=modified,
                transition_count=len(transitions), runtime_s=elapsed, events_s=slots * duration / elapsed,
                writes_s=len(latency) / elapsed, write_p50_ms=percentile(latency, .5),
                write_p95_ms=percentile(latency, .95), transition_p95_ms=percentile(transitions, .95),
                transitions_over_1s=sum(ms > 1000 for ms in transitions),
                read_p95_ms=percentile(queries, .95), mongod_cpu_pct_one_core=cpu_pct,
                verified_slots=slots)


def summarize(rows):
    fields = ("slots", "seconds", "probability", "policy")
    key = lambda row: tuple(row[field] for field in fields)
    summaries = []
    for _, group in groupby(sorted(rows, key=key), key=key):
        trials = list(group)
        entry = {field: trials[0][field] for field in fields}
        entry["repeats"] = len(trials)
        for field in ("requests", "modified", "runtime_s", "events_s", "writes_s", "write_p50_ms",
                      "write_p95_ms", "transition_p95_ms", "read_p95_ms", "mongod_cpu_pct_one_core"):
            values = [r[field] for r in trials if r[field] is not None]
            entry[field + "_mean"] = statistics.mean(values) if values else None
            entry[field + "_sd"] = statistics.stdev(values) if len(values) > 1 else None
        summaries.append(entry)
    return summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    local = Path(".local/bin/mongod.exe")
    parser.add_argument("--mongod", default=os.environ.get("MONGOD", str(local.resolve()) if local.exists() else "mongod"))
    parser.add_argument("--slots", type=int, nargs="+", default=[8, 24])
    parser.add_argument("--seconds", type=int, default=120)
    parser.add_argument("--probabilities", type=float, nargs="+", default=[.01, .10])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", type=Path, default=Path("results/live"))
    args = parser.parse_args()
    if min(args.slots + [args.seconds, args.repeats]) < 1 or any(not 0 <= p <= 1 for p in args.probabilities):
        parser.error("Use positive dimensions and probabilities in [0, 1].")
    args.output.mkdir(exist_ok=True, parents=True)
    with local_lab(args.mongod) as (db, gateway, display, pid):
        server = psutil.Process(pid)
        metadata = dict(python=platform.python_version(), mongodb=db.client.server_info()["version"],
                        pymongo=pymongo.version, numpy=np.__version__, platform=platform.platform(),
                        processor=platform.processor(), logical_cpus=os.cpu_count(), ram_gib=round(psutil.virtual_memory().total / 2**30, 2),
                        write_concern={"w": 1, "j": True}, pool_size=1, cache_gib=.25,
                        topology="private loopback standalone; one serial writer", background_load="uncontrolled desktop")
        checks = integrity(db, gateway, display)
        (args.output / "environment.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        (args.output / "integrity.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
        rows = []
        for n in args.slots:
            for probability in args.probabilities:
                for rep in range(args.repeats):
                    offset = rep % len(POLICIES)
                    for position, policy in enumerate(POLICIES[offset:] + POLICIES[:offset], 1):
                        rows.append(run(db, gateway, display, server, n, args.seconds, probability, policy, rep + 1, position))
                    write_csv(args.output / "runs.csv", rows)
                    print(f"{n} bays, p={probability}, repeat {rep+1}: four policies verified", flush=True)
        write_csv(args.output / "summary.csv", summarize(rows))


if __name__ == "__main__":
    main()

