import unittest
from copy import deepcopy

import field_review
import keiba_bot as kb


class FieldReviewTest(unittest.TestCase):
    def setUp(self):
        self.horses = {str(i): dict(name=f"馬{i}", jockey=f"騎手{i}",
                                    tactic_place=.25, review_d=[1400, [], 0, .25],
                                    hist=[dict(rank=2, pop=4, field_size=10, pas="2-2")])
                       for i in range(1, 5)}
        self.scores = {u: dict(jockey_p_base=p, score_ability=40, score_5=40,
                               score_2=10, score_4=2, score_6=3)
                       for u, p in zip(self.horses, (15, 10, 5, 0))}

    def apply(self):
        field_review.apply(self.horses, self.scores, kb._deterministic_total)
        return field_review.shortlist(self.horses, self.scores, kb._deterministic_total, "浦和")

    def test_caps_and_rebuild(self):
        self.assertEqual(self.apply(), ["1", "2", "3"])
        self.assertEqual([s["score_field"] for s in self.scores.values()], [5, 2, -2, -5])
        before = deepcopy(self.scores)
        self.apply()
        self.assertEqual(before, self.scores)
        self.scores["4"]["score_chokyo_top"] = 8
        self.apply()
        self.assertEqual(kb._deterministic_total(self.scores["4"]), 48)
        self.assertEqual(self.scores["4"]["score_field"], -5)

    def test_separate_partner_ranking_and_missing_estimate(self):
        self.horses["4"]["review_d"][3] = .95
        self.horses["3"]["tactic_place"] = None
        self.horses["3"]["review_d"][3] = 0
        self.assertEqual(self.apply(), ["1", "4", "3"])
        for course in ("川崎", "大井"):
            self.assertEqual(field_review.shortlist(self.horses, self.scores, kb._deterministic_total, course),
                             ["1", "2", "3"])
        self.assertEqual(self.scores["3"]["partner_points"], 45)
        self.assertEqual(self.scores["4"]["partner_points"], 53)
        self.assertEqual(kb._deterministic_total(self.scores["4"]), 40)
        # 今回の人気・着順は読み込まない。予測値不足時は総合点順。
        self.horses["1"].update(pop=14, rank=11)
        self.assertEqual(self.apply(), ["1", "4", "3"])
        self.horses["2"].pop("review_d")
        self.assertEqual(self.apply(), ["1", "2", "3"])

    def test_scratch_and_ties(self):
        self.horses["1"]["scratched"] = True
        self.assertEqual(self.apply(), ["2", "3", "4"])
        self.assertEqual(self.scores["2"]["field_jockey_mean"], 5)
        self.assertNotIn("score_field", self.scores["1"])
        for sc in self.scores.values():
            sc["jockey_p_base"] = 2
        self.horses = dict(reversed(list(self.horses.items())))
        self.assertEqual(self.apply(), ["2", "3", "4"])

    def test_exclusions_clear_old_values(self):
        for key, value in (("is_newcomer", True), ("exchange_form", {}), ("jockey_p_enabled", False),
                           ("jockey_p_base", None)):
            self.apply()
            self.scores["1"][key] = value
            self.assertFalse(self.apply())
            self.assertNotIn("score_field", self.scores["2"])
            self.setUp()

    def test_render_and_parse(self):
        text, grades = kb.format_deterministic_evaluation(self.horses, {}, self.scores, {})
        self.assertEqual(text.count("⑨補正"), 4)
        self.assertIn("⑨補正+5（騎手基礎P15／平均7.5）", text)
        self.assertIn("⑨補正-5", text)
        self.assertEqual(grades, kb._grades_from_ai_detail_totals(text))
        listing = kb.build_evaluation_list(grades, self.horses, self.scores)
        self.assertIn("3着内候補　[1][2][3]（総合点順）", listing)
        listing = kb.build_evaluation_list(grades, self.horses, self.scores, "船橋")
        self.assertIn("3着内候補　最高点[1] ＋ 相手[2][3]", listing)
        self.assertEqual(text, kb.format_deterministic_evaluation(self.horses, {}, self.scores, {})[0])
