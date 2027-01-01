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

    def expand(self, grade, estimate):
        h, sc = self.h["3"], self.s["3"]
        ctx = tg.nankan_form._context(h, sc, self.totals["3"])
        return tg._expand(grade, h, sc, 10, ctx, (0, 45), estimate)[0]

    def test_leader_addition_checks_past_pace(self):
        self.h["3"]["tactic_rank"] = 1
        self.assertEqual(self.expand("B", .65), "A")
        self.assertEqual(self.expand("B", .6499), "B")
        self.h["3"]["review_d"][1][0][6] = 2.1
        self.assertEqual(self.expand("B", .65), "B")
        self.h["3"]["review_d"][1].clear()
        self.assertEqual(self.expand("B", .8), "B")

    def test_competing_signals(self):
        self.h["3"]["class_form"] = (.7, .30)
        with patch.object(tg.nankan_form, "_screen", return_value=.75):
            self.assertEqual(self.expand("B", .65), "A")
            self.assertEqual(self.expand("B", .64), "B")
            self.assertEqual(self.expand("S", .8), "S")
            self.assertEqual(self.expand("A", .15), "A")
            self.assertEqual(self.expand("E", .8), "E")

    def test_multiple_downward_steps_are_not_chained(self):
        self.s["5"].update(common_speed_rank=9, score_ability=13, score_6=0)
        self.h["5"].update(tactic_rank=9, tactic_place=.04, class_form=(.021, .01))
        # 既存CがDになる場合と、新しい拡大で初めてDになる場合を区別する。
        self.h["5"]["class_form"] = (.10, .02)
        self.h["5"]["hist"] = [dict(field_size=10, rank=10, pop=9)] * 3
        with patch.object(tg, "_estimate", return_value=.04):
            self.assertEqual(self.check()["馬5"], "D")
            self.assertIn("速度指数", self.s["5"]["boundary_note"])

    def test_extra_d_limits(self):
        self.s["3"].update(common_speed_rank=8, score_ability=15)
        self.h["3"].update(tactic_rank=8, tactic_place=.12)
        self.assertEqual(self.expand("C", .12), "D")
        self.assertEqual(self.expand("C", .121), "C")
        self.h["3"]["tactic_rank"] = 99
        self.assertEqual(self.expand("C", .05), "C")
        self.h["3"]["tactic_place"] = -.01
        self.assertEqual(self.expand("C", .05), "D")

    def test_extra_e_keeps_possible_rebounds(self):
        self.s["3"].update(common_speed_rank=8, score_ability=27)
        self.h["3"]["hist"] = [dict(field_size=10, rank=9, pop=8)] * 3
        self.assertEqual(self.expand("D", .05), "E")
        self.assertEqual(self.expand("D", .051), "D")
        self.h["3"]["hist"].pop()
        self.assertEqual(self.expand("D", .05), "D")
        self.s["3"].update(score_6=3, score_ability=24)
        self.h["3"]["class_form"] = (.03, .01)
        self.assertEqual(self.expand("D", .05), "E")
        self.s["3"].update(common_speed_rank=5, score_6=5)
        self.assertEqual(self.expand("D", .05), "C")
        self.s["3"].update(common_speed_rank=9, score_ability=30)
        self.h["3"]["tactic_rank"] = 5
        self.assertEqual(self.expand("D", .04), "C")

    def test_keep_existing_head_to_head_order(self):
        self.h["3"]["tactic_rank"] = 1
        links = [dict(winner="馬4", loser="馬3", strength="clear")]
        with patch.object(tg, "_estimate", return_value=.66):
            self.assertEqual(self.check(links)["馬3"], "B")
            self.assertNotIn("sab_note", self.s["3"])
            self.assertEqual(self.check()["馬3"], "A")
