import unittest

from parking.model import Bay, NEVER, availability, readings
from parking.simulate import simulate


class PolicyTests(unittest.TestCase):
    def test_boundaries_after_transition(self):
        bay = Bay()
        writes = []
        save = lambda *args: writes.append(args)
        for t in range(100):
            bay.accept("adaptive", t, t >= 4, save)
        self.assertEqual([r[1] for r in writes], [0, 4, 14, 24, 34, 94])
        self.assertEqual([r[3] for r in writes], [NEVER, 4, 4, 4, 4, 4])

    def test_initialization_is_quiet(self):
        result = simulate(1, 65, 0, "adaptive")
        self.assertEqual((result["requests"], result["max_age_s"]), (2, 59))

    def test_failed_ack_does_not_advance(self):
        bay = Bay()
        def fail(*_):
            raise ConnectionError("unacknowledged")
        with self.assertRaises(ConnectionError):
            bay.accept("adaptive", 1, True, fail)
        self.assertEqual(bay, Bay())
        self.assertEqual(bay.accept("adaptive", 1, True, lambda *_: None), "initial")

    def test_invalid_input_and_suppressed_watermark(self):
        bay = Bay()
        save = lambda *_: None
        for t, value in [(-1, True), (False, True), (1, 1), (1, "false")]:
            with self.assertRaises(ValueError):
                bay.accept("adaptive", t, value, save)
        bay.accept("adaptive", 0, False, save)
        self.assertEqual(bay.accept("adaptive", 5, False, save), "suppressed")
        self.assertEqual(bay.accept("adaptive", 4, True, save), "stale")
        self.assertEqual(bay.accept("adaptive", 5, True, save), "stale")
        self.assertFalse(bay.occupied)

    def test_independent_scalar_trace_and_decisions(self):
        for p in (0, .01, .1, 1):
            expected, seed, occupied = [], 1, False
            for t in range(600):
                if t:
                    seed = (1664525 * seed + 1013904223) % 2**32
                    occupied ^= seed / 2**32 < p
                expected.append(occupied)
            self.assertEqual(expected, [bool(v[0]) for _, v in readings(1, 600, p)])
            for policy in ("periodic", "change", "fixed", "adaptive"):
                count = 0
                bay = Bay()
                for t, value in enumerate(expected):
                    decision = bay.accept(policy, t, value, lambda *_: None)
                    count += decision != "suppressed"
                    self.assertEqual(bay.occupied, value)
                self.assertEqual(count, simulate(1, 600, p, policy)["requests"])

    def test_reference_condition(self):
        adaptive = simulate(1000, 600, .01, "adaptive")
        self.assertEqual([adaptive[k] for k in ("requests", "transitions", "heartbeats", "max_age_s",
                                                "missed_transitions", "target_violations")],
                         [26551, 6050, 19501, 59, 0, 0])
        self.assertEqual(simulate(1000, 600, .01, "fixed")["target_violations"], 95067)

    def test_vacancy_does_not_reappear_after_silence(self):
        self.assertEqual(availability(False, 0, None, 60), "free")
        self.assertEqual(availability(False, 0, None, 61), "unknown")
        self.assertEqual(availability(False, 1, 1, 12), "unknown")
        self.assertEqual(availability(False, 1, 1, 42), "unknown")
        self.assertEqual(availability(True, 31, 1, 91), "occupied")
        self.assertEqual(availability(True, 31, 1, 92), "unknown")

