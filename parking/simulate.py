"""Reproduce the complete trace experiment, including the heartbeat sensitivity study."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .model import NEVER, POLICIES, readings, should_write


def simulate(slots, seconds, probability, policy, quiet=60):
    confirmed = np.full(slots, -1, dtype=np.int64)
    changed = np.full_like(confirmed, NEVER)
    stored = np.zeros(slots, dtype=bool)
    previous = stored.copy()
    requests = transitions = errors = missed = violations = max_age = peak = 0
    for t, truth in readings(slots, seconds, probability):
        transition = truth != previous
        transitions += int(transition.sum())
        write = should_write(policy, confirmed < 0, (confirmed >= 0) & (truth != stored),
                             t - confirmed, t - changed, quiet)
        changed[write & (confirmed >= 0) & (truth != stored)] = t
        confirmed[write] = t
        stored[write] = truth[write]
        count = int(write.sum())
        requests += count
        peak = max(peak, count)
        age = t - confirmed
        max_age = max(max_age, int(age.max()))
        mismatch = stored != truth
        errors += int(mismatch.sum())
        missed += int((mismatch & transition).sum())
        violations += int((age > np.where(t - changed <= 30, 10, 60)).sum())
        previous = truth
    events = slots * seconds
    return dict(slots=slots, seconds=seconds, probability=probability, policy=policy, quiet=quiet,
                events=events, transitions=transitions, requests=requests,
                heartbeats=requests - slots - (transitions - missed), peak_requests_s=peak,
                reduction_pct=round(100 * (1 - requests / events), 4),
                state_errors=errors, missed_transitions=missed, max_age_s=max_age,
                target_violations=violations)


def write_csv(path, rows):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("results/simulation.csv"))
    args = parser.parse_args()
    rows = [simulate(n, 600, p, policy) for n in (100, 1000, 10000)
            for p in (.001, .01, .1) for policy in POLICIES]
    rows.extend(simulate(1000, 600, .01, "adaptive", quiet) for quiet in (30, 120))
    write_csv(args.output, rows)
    print(f"Wrote {len(rows)} comparisons to {args.output}")


if __name__ == "__main__":
    main()

