"""Sanity checks: python -m unittest"""
import unittest

from sim import Config, recovery_time, run, tail


class SimTest(unittest.TestCase):
    def test_healthy_service_answers_everything(self):
        out = run(Config(load=0.6, trigger=0.0, horizon=60.0))
        self.assertEqual(sum(out["failed"]), 0)
        self.assertEqual(sum(out["sent"]), sum(out["fresh"]))      # no retries needed
        self.assertAlmostEqual(tail(out, "ok"), 600, delta=20)

    def test_throughput_stops_at_capacity(self):
        out = run(Config(load=1.5, attempts=1, trigger=0.0, queue_limit=100, horizon=60.0))
        self.assertAlmostEqual(tail(out, "ok"), 1000, delta=30)

    def test_every_request_ends_once(self):
        out = run(Config(load=0.6, base=0.1, trigger=5.0, horizon=60.0))
        ended = sum(out["ok"]) + sum(out["failed"])
        self.assertLessEqual(ended, sum(out["fresh"]))
        self.assertGreater(ended, sum(out["fresh"]) - 600 * 6)     # only the last few in flight

    def test_attempt_cap_and_budget(self):
        bad = dict(load=0.6, trigger=60.0, horizon=80.0)
        full = run(Config(**bad, base=0.1))
        self.assertLessEqual(sum(full["sent"]), 3 * sum(full["fresh"]))
        b = run(Config(**bad, base=0.1, budget=0.1))
        self.assertLessEqual(sum(b["sent"]), 1.1 * sum(b["fresh"]) + 100)

    def test_budget_earned_by_success_stops_retries_when_nothing_succeeds(self):
        bad = dict(load=0.6, trigger=60.0, horizon=80.0, base=0.1, budget=0.1)
        fresh, success = run(Config(**bad)), run(Config(**bad, budget_from="success"))
        extra = lambda o: sum(o["sent"][30:80]) - sum(o["fresh"][30:80])
        self.assertGreater(extra(fresh), 2000)
        self.assertLess(extra(success), 700)

    def test_newest_first_recovers_where_oldest_first_does_not(self):
        c = dict(load=0.6, base=0.1, trigger=10.0, horizon=90.0)
        self.assertIsNone(recovery_time(run(Config(**c)), Config(**c)))
        self.assertIsNotNone(recovery_time(run(Config(**c, lifo=True)), Config(**c)))

    def test_same_seed_same_result(self):
        c = Config(trigger=2.0, horizon=40.0)
        self.assertEqual(run(c), run(c))

    def test_recovery_time_none_when_stuck(self):
        c = Config(load=0.6, trigger=10.0, horizon=90.0)
        self.assertIsNone(recovery_time(run(c), c))


if __name__ == "__main__":
    unittest.main()
