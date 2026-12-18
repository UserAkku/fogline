import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import metrics  # noqa: E402
from core.model import LogisticModel, fit_platt, train  # noqa: E402

FEATS = ["a", "b"]


def rows(n=40):
    data, labels = [], []
    for i in range(n):
        good = i % 2 == 0
        data.append({"a": 1.0 if good else -1.0, "b": 0.5 if good else -0.5})
        labels.append(1 if good else 0)
    return data, labels


class ModelTests(unittest.TestCase):
    def test_learns_a_separable_problem(self):
        data, labels = rows()
        model, _ = train(FEATS, data, labels, l2=0.1)
        high = model.predict_proba({"a": 1.0, "b": 0.5})
        low = model.predict_proba({"a": -1.0, "b": -0.5})
        self.assertGreater(high, 0.8)
        self.assertLess(low, 0.2)

    def test_probabilities_are_probabilities(self):
        data, labels = rows()
        model, _ = train(FEATS, data, labels)
        for x in data:
            p = model.predict_proba(x)
            self.assertGreaterEqual(p, 0.0)
            self.assertLessEqual(p, 1.0)

    def test_roundtrip_through_json(self):
        data, labels = rows()
        model, _ = train(FEATS, data, labels)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "m.json")
            model.save(path)
            loaded = LogisticModel.load(path)
            self.assertAlmostEqual(model.predict_proba(data[0]), loaded.predict_proba(data[0]), places=9)

    def test_contributions_are_ordered_by_absolute_weight(self):
        data, labels = rows()
        model, _ = train(FEATS, data, labels)
        contribs = model.contributions(data[0])
        self.assertEqual([abs(c[1]) for c in contribs], sorted([abs(c[1]) for c in contribs], reverse=True))

    def test_platt_is_monotone(self):
        a, b = fit_platt([-3, -1, 0, 1, 3], [0, 0, 0, 1, 1])
        self.assertGreater(a, 0)


class MetricTests(unittest.TestCase):
    def test_auc_perfect_and_chance(self):
        self.assertEqual(metrics.auc([0.1, 0.9], [0, 1]), 1.0)
        self.assertEqual(metrics.auc([0.5, 0.5], [0, 1]), 0.5)

    def test_brier(self):
        self.assertAlmostEqual(metrics.brier([1.0, 0.0], [1, 0]), 0.0)
        self.assertAlmostEqual(metrics.brier([0.0, 1.0], [1, 0]), 1.0)

    def test_confusion_counts(self):
        m = metrics.prf([0.9, 0.8, 0.2, 0.1], [1, 0, 1, 0], 0.5)
        self.assertEqual((m["tp"], m["fp"], m["fn"], m["tn"]), (1, 1, 1, 1))


if __name__ == "__main__":
    unittest.main()
