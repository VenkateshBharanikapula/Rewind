import unittest
from datetime import timedelta

from rewind.core.constants import Severity
from rewind.correlation.engine import ProblemSpec, classify, score_changes, temporal_points
from rewind.domain.models import Change
from tests.helpers import T0

PROBLEM = T0 + timedelta(hours=1)


def change(etype, name, minutes_before, sev=Severity.MEDIUM, ctype="added"):
    return Change(etype, name, name, ctype, occurred_at=PROBLEM - timedelta(minutes=minutes_before),
                  semantic_text=name, severity=sev, why="because", id=abs(hash(name)) % 10000)


def score(changes, series=lambda *_: [], boots=lambda _t: False, present=lambda _c: True, kind="slow_pc"):
    return score_changes(changes, ProblemSpec(kind, PROBLEM), series, PROBLEM + timedelta(hours=2), boots, present)


class CorrelationTests(unittest.TestCase):
    def test_closer_changes_score_higher(self):
        near, far = temporal_points(PROBLEM - timedelta(minutes=2), PROBLEM, timedelta(hours=2), timedelta(minutes=15))[0], \
            temporal_points(PROBLEM - timedelta(minutes=100), PROBLEM, timedelta(hours=2), timedelta(minutes=15))[0]
        self.assertGreater(near, far)

    def test_driver_beats_wallpaper_like_noise(self):
        f = score([change("driver", "GPU driver", 2, Severity.MEDIUM), change("environment", "WALLPAPER", 2, Severity.INFO)], kind="crash")
        self.assertEqual(f[0].change.display_name, "GPU driver")
        self.assertGreater(f[0].score - f[1].score, 20)

    def test_changes_outside_window_are_ignored(self):
        self.assertEqual(score([change("service", "old", 600)]), [])

    def test_resource_shift_adds_points_and_explanation(self):
        occ = PROBLEM - timedelta(minutes=30)

        def series(name, a, b):
            if name != "cpu_usage_pct":
                return []
            return [(t, 3.0 if t < occ else 10.0) for t in (occ - timedelta(minutes=20), occ + timedelta(minutes=20))
                    if a <= t <= b]
        with_shift = score([change("service", "svc", 30)], series=series)[0]
        without = score([change("service", "svc", 30)])[0]
        self.assertEqual(with_shift.score - without.score, 15)
        self.assertTrue(any(r.label == "Resource shift" for r in with_shift.reasons))

    def test_persistence_across_reboot(self):
        a = score([change("service", "s", 10)], boots=lambda _t: True)[0].score
        b = score([change("service", "s", 10)], boots=lambda _t: False)[0].score
        self.assertEqual(a - b, 5)

    def test_every_finding_explains_itself_and_never_claims_causation(self):
        for f in score([change("startup", "x", 5)]):
            self.assertTrue(f.reasons)
            blob = " ".join(r.explanation for r in f.reasons).lower()
            self.assertNotIn("caused", blob)

    def test_classification_bands(self):
        self.assertEqual(classify(80), "Strongly correlated")
        self.assertEqual(classify(50), "Moderately correlated")
        self.assertEqual(classify(25), "Weakly correlated")
        self.assertEqual(classify(5), "Unlikely to be related")

    def test_score_capped_at_100(self):
        self.assertLessEqual(score([change("service", "s", 0, Severity.CRITICAL)], boots=lambda _t: True)[0].score, 100)


if __name__ == "__main__":
    unittest.main()
