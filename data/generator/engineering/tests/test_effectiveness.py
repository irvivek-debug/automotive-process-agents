"""U4: the change-effectiveness signal is real and measurable from the data alone.

Ground truth (claim rates before/after cut-in) is computed live from warranty_claims,
eng_effectivity and mfg_vehicles using the same metrics module the generator used. The
sidecar only says which ECOs were *designed* to work — the mutation control — never the answer.
"""

import unittest

from helpers import config, estate, intent, q

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from engineering.common import d  # noqa: E402
from engineering.metrics import claim_rate, exposure_months, poisson_z, split_before_after  # noqa: E402

WINDOW = (d(config.CLAIM_WINDOW[0]), d(config.CLAIM_WINDOW[1]))


def rates_for(c, eco_id, failure_mode_id):
    """Claims attributed to this failure mode, split by whether the vehicle was built before or
    after the ECO's cut-in for its trim. DTC alone is ambiguous across modes (deliberately), so
    attribution is read from claim_failure_attribution."""
    effs = q(c, "SELECT trim_id, cut_in_date FROM eng.eng_effectivity WHERE eco_id=?", (eco_id,))
    before_v, after_v, before_n, after_n = [], [], 0, 0
    for e in effs:
        vehicles = q(c, "SELECT vin, production_date FROM mes.mfg_vehicles WHERE trim_id=?", (e["trim_id"],))
        b, a = split_before_after(vehicles, d(e["cut_in_date"]))
        before_v += b
        after_v += a
        for group, is_before in ((b, True), (a, False)):
            vins = [v["vin"] for v in group]
            n = 0
            for k in range(0, len(vins), 400):
                chunk = vins[k:k + 400]
                n += q(c, f"""SELECT COUNT(*) n FROM eng.claim_failure_attribution x JOIN war.warranty_claims w ON w.claim_id=x.claim_id
                              WHERE x.failure_mode_id=? AND w.vin IN ({','.join('?' for _ in chunk)})""", (failure_mode_id,) + tuple(chunk))[0]["n"]
            if is_before:
                before_n += n
            else:
                after_n += n
    return claim_rate(before_n, before_v, WINDOW), claim_rate(after_n, after_v, WINDOW), before_n, after_n


class TestEffectiveness(unittest.TestCase):
    """The verifier's own statistic: expected post-cut-in claims at the pre-cut-in rate, and how
    many standard deviations the observed count sits from it."""

    def setUp(self):
        self.c = estate()
        self.intent = intent()

    def _stats(self, x):
        effs = q(self.c, "SELECT trim_id, cut_in_date FROM eng.eng_effectivity WHERE eco_id=?", (x["eco_id"],))
        after_v = []
        for e in effs:
            vehicles = q(self.c, "SELECT vin, production_date FROM mes.mfg_vehicles WHERE trim_id=?", (e["trim_id"],))
            after_v += split_before_after(vehicles, d(e["cut_in_date"]))[1]
        before, after, bn, an = rates_for(self.c, x["eco_id"], x["failure_mode_id"])
        expected_after = before * sum(exposure_months(d(v["production_date"]), WINDOW) for v in after_v)
        return before, after, bn, an, expected_after, poisson_z(an, expected_after)

    def test_designed_effective_ecos_show_a_significant_drop(self):
        hits, detail = 0, []
        for x in self.intent["effective"]:
            if not x["eco_id"]:
                continue
            before, after, bn, an, exp, z = self._stats(x)
            drop = (before - after) / before if before else 0.0
            detail.append((x["eco_id"], bn, an, round(exp, 1), round(drop, 2), round(z, 2)))
            if drop >= config.EFFECTIVE_ECO_DROP_MIN and z <= config.EFFECTIVE_ECO_Z_MAX:
                hits += 1
        self.assertGreaterEqual(hits, config.EFFECTIVE_ECO_MIN, detail)

    def test_designed_ineffective_ecos_are_consistent_with_no_effect(self):
        hits, detail = 0, []
        for x in self.intent["ineffective"]:
            if not x["eco_id"]:
                continue
            before, after, bn, an, exp, z = self._stats(x)
            detail.append((x["eco_id"], bn, an, round(exp, 1), round(z, 2)))
            if abs(z) <= config.INEFFECTIVE_ECO_Z_MAX:
                hits += 1
        self.assertGreaterEqual(hits, config.INEFFECTIVE_ECO_MIN, detail)

    def test_zero_exposure_is_an_error_not_a_zero(self):
        with self.assertRaises(ZeroDivisionError):
            claim_rate(0, [], WINDOW)
        with self.assertRaises(ZeroDivisionError):
            poisson_z(0, 0.0)


if __name__ == "__main__":
    unittest.main()
