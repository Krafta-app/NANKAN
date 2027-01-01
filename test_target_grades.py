import unittest
from datetime import date
from unittest.mock import patch

import class_form
import nankan_tactics
import target_grades as tg


class TargetGradesTests(unittest.TestCase):
    def setUp(self):
        self.names = {str(i): f"馬{i}" for i in range(1, 11)}
        self.h = {
            u: dict(name=nm, class_form=(.30, .10), tactic_place=.8, form_estimate=.86,
                    review_d=(1200, [[i, 2, 10, 1, 1200, 3, .5, "騎手"] for i in (5, 4, 3, 2)], 1, .8),
                    hist=[dict(field_size=10, rank=1, pop=1)] * 3)
            for u, nm in self.names.items()
        }
        self.s = {u: dict(grade_kind="通常戦", jockey_p_base=7, common_speed_rank=2,
                          score_5=30, score_6=4, score_ability=30) for u in self.h}
        self.g = dict(zip(self.names.values(), "SABBCDCDEB"))
        self.totals = {u: 45 for u in self.h}
        self.totals["2"] = 80

    def check(self, locks=()):
        return tg.apply(self.g, self.h, self.s, self.names, self.totals, locks)

    def test_s_needs_two_estimates(self):
        with patch.object(tg, "_estimate", return_value=.85):
            self.assertEqual(self.check()["馬2"], "A")
            self.h["2"]["class_form"] = (.88, .50)
            self.assertEqual(self.check()["馬2"], "S")
            self.assertIn("勝ち切る", self.s["2"]["boundary_note"])
            self.assertEqual(self.g["馬2"], "A")
            self.assertEqual(self.totals["2"], 80)

    def test_a_and_b(self):
        with patch.object(tg, "_estimate", return_value=.34):
            self.assertEqual(self.check()["馬2"], "A")
            self.h["2"]["review_d"][1][0][6] = 2
            self.assertEqual(self.check()["馬2"], "B")
            self.assertIn("近3走", self.s["2"]["sab_note"])
            self.assertEqual(self.check()["馬5"], "C")
        with patch.object(tg, "_estimate", return_value=.35):
            self.assertEqual(self.check()["馬5"], "B")
        with patch.object(tg, "_estimate", return_value=.24):
            self.assertEqual(self.check()["馬3"], "C")

    def test_protect_strong(self):
        self.totals["2"] = 50
        with patch.object(tg, "_estimate", return_value=.3):
            self.assertEqual(self.check([dict(winner="馬2", loser="馬3", strength="strong")])["馬2"], "A")
            self.assertNotIn("sab_note", self.s["2"])

    def test_d_needs_horse_and_rider(self):
        self.h["6"]["class_form"] = (.05, .02)
        self.assertEqual(self.check()["馬6"], "C")
        self.s["6"]["jockey_p_base"] = 3
        self.assertEqual(self.check()["馬6"], "D")
        self.h["6"]["class_form"] = (.051, .02)
        self.assertEqual(self.check()["馬6"], "C")

    def test_additional_d(self):
        self.h["5"]["class_form"] = (.07, .02)
        self.assertEqual(self.check()["馬5"], "D")
        self.h["5"]["class_form"] = (.071, .02)
        self.assertEqual(self.check()["馬5"], "C")

    def test_extra_e(self):
        self.h["6"].update(form_estimate=.019, tactic_place=.01, review_d=[1200, [[1]], 0, .01])
        self.s["6"].update(score_5=25, score_6=3, score_ability=24, common_speed_rank=9)
        self.totals["6"] = 5
        self.assertEqual(self.check()["馬6"], "E")
        self.assertIn("複勝圏", self.s["6"]["boundary_note"])
        self.s["6"]["score_6"] = None
        self.assertNotEqual(self.check()["馬6"], "E")

    def test_sparse_and_old(self):
        for h in self.h.values():
            h["class_form"] = None
        self.assertEqual(self.check(), {**self.g, "馬6": "C", "馬8": "C"})
        for h in self.h.values():
            del h["class_form"]
        self.assertEqual(self.check(), self.g)

    def test_scratch_and_special(self):
        for policy in ("新馬戦", "JRA交流戦"):
            self.s["2"]["grade_kind"] = policy
            self.assertEqual(self.check(), self.g)
        self.s["2"]["grade_kind"] = "通常戦"
        self.h["6"]["scratched"] = True
        self.assertEqual(self.check()["馬6"], "D")

    def test_past_only(self):
        self.assertEqual(class_form._before([(1,), (2,), (366,), (367,), (368,)], 367, 10), [(2,), (366,)])
        self.assertEqual(class_form.predict(object(), date(2026, 6, 30), "川崎", 1400, self.h), {})
        with patch.object(class_form, "features", return_value={"1": [0.] * 240}):
            y, w = class_form.predict(object(), date(2027, 1, 2), "川崎", 1400, self.h)["1"]
            self.assertTrue(0 < w < 1 and 0 < y < 1)

    def test_no_corner_records(self):
        with patch.object(nankan_tactics, "card", return_value={"cat": "通常"}), \
                patch.object(nankan_tactics, "estimate", return_value=None):
            result = nankan_tactics.forecast(object(), date(2027, 1, 2), "川崎", 1400, "",
                                             self.h, list(self.h), "M", {}, False)
        self.assertIsNone(result)
        self.assertTrue(all(h["class_form"] is None for h in self.h.values()))
