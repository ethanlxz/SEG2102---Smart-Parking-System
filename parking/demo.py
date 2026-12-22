"""Show what a parking operator would see during transitions and sensor silence."""
import argparse
import os
from pathlib import Path

from .database import journaled, reset_slots, second, writer
from .lab import local_lab
from .model import Bay, availability


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    local = Path(".local/bin/mongod.exe")
    parser.add_argument("--mongod", default=os.getenv("MONGOD", str(local.resolve()) if local.exists() else "mongod"))
    args = parser.parse_args()
    with local_lab(args.mongod) as (setup, gateway, display, _):
        reset_slots(setup, 1)
        bay = Bay()
        persist = writer(journaled(gateway), 1)
        print("One bay, adaptive policy, accelerated sensor clock\n")
        print(f"{'Second':>6}  {'Sensor reading':<16} {'Decision':<13} {'Confirmed at':>12}  Display")
        timeline = [(0, False), (1, False), (2, True), (12, True), (14, False),
                    (15, False), (25, None), (60, None), (61, False), (74, False)]
        for t, value in timeline:
            decision = "no message" if value is None else bay.accept("adaptive", t, value, persist)
            record = display.parking_slots.find_one({"_id": 1})
            confirmed = second(record["lastConfirmedAt"])
            shown = availability(record["occupied"], confirmed, second(record["lastChangedAt"]), t)
            reading = "silence" if value is None else ("occupied" if value else "free")
            print(f"{t:6d}  {reading:<16} {decision:<13} {confirmed:12d}  {shown}")


if __name__ == "__main__":
    main()

