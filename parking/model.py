"""Common sensor trace, update decision and vacancy expiry rules."""
from dataclasses import dataclass

import numpy as np

POLICIES = ("periodic", "change", "fixed", "adaptive")
NEVER = -10**12


def readings(slots, seconds, probability):
    if slots < 1 or seconds < 1 or not 0 <= probability <= 1:
        raise ValueError("Use positive capacity and duration and a probability in [0, 1].")
    seed = np.arange(1, slots + 1, dtype=np.uint32)
    occupied = np.zeros(slots, dtype=bool)
    for second in range(seconds):
        if second:
            seed = seed * np.uint32(1664525) + np.uint32(1013904223)
            occupied ^= seed < probability * 2**32
        yield second, occupied.copy()


def should_write(policy, first, transition, age, since_change, quiet=60):
    """Accept scalar booleans or NumPy masks with identical boundary semantics."""
    required = first | transition
    if policy == "periodic":
        return required | True
    if policy == "change":
        return required
    if policy == "fixed":
        return required | (age >= quiet)
    if policy == "adaptive":
        return required | (age >= quiet) | ((since_change <= 30) & (age >= 10))
    raise ValueError(f"Unknown policy {policy!r}")


def availability(occupied, confirmed, changed, now):
    """Read-side service target. An expired vacancy stays unknown until refreshed."""
    if confirmed < 0 or now < confirmed:
        return "unknown"
    next_active = confirmed + 10
    deadline = next_active if changed is not None and next_active <= changed + 30 else confirmed + 60
    if now > deadline:
        return "unknown"
    return "occupied" if occupied else "free"


@dataclass
class Bay:
    occupied: bool = False
    confirmed: int = -1
    changed: int = NEVER
    seen: int = -1

    def accept(self, policy, sequence, occupied, persist, *, snapshot=False):
        """The trace sequence is also its observation second. One owner per bay.

        A restart must begin at a fresh source snapshot beyond all pre-restart
        messages. The caller replays an unacknowledged event before advancing.
        """
        if type(sequence) is not int or sequence < 0 or type(occupied) is not bool:
            raise ValueError("Expected a nonnegative integer second and Boolean occupancy.")
        if sequence <= self.seen:
            return "stale"
        first = self.confirmed < 0
        transition = not first and self.occupied != occupied
        if snapshot or should_write(policy, first, transition, sequence - self.confirmed, sequence - self.changed):
            changed = sequence if transition else self.changed
            persist(self.confirmed, sequence, occupied, changed)
            self.occupied, self.confirmed, self.changed = occupied, sequence, changed
            decision = "initial" if first else "transition" if transition else "heartbeat"
        else:
            decision = "suppressed"
        self.seen = sequence
        return decision

