import unittest
import keiba_bot as kb


class ScoreLeaderTest(unittest.TestCase):
    def test_leader_and_ties_leave_grades_intact(self):
        horses = {"2": {"name": "ピュアクローム"}, "3": {"name": "エルキーオ"},
                  "14": {"name": "アクシュラ"}}
        grades = {h["name"]: "A" for h in horses.values()}
        scores = {u: {"score_5": v} for u, v in zip(horses, (59, 63, 54))}
        lines = kb.build_evaluation_list(grades, horses, scores).splitlines()
        self.assertEqual(lines[0], "【総合評価】  A[2][3][14]")
        self.assertEqual(lines[1], "最高点 [3]エルキーオ 63点（次点と4点差）")
        scores["2"]["score_pace"] = 4
        self.assertEqual(kb._score_leader_line(horses, scores), "最高点（同点） [2][3] 63点")
        del scores["14"]
        self.assertEqual(kb._score_leader_line(horses, scores), "")


class GradePolicyTests(unittest.TestCase):
    def test_s_boundaries(self):
        for high, low, expected in ((70, 55, "S"), (70, 56, "A"), (69, 40, "A"),
                                     (80, 60, "S"), (89, 88, "A"), (90, 89, "S")):
            with self.subTest(high=high, low=low):
                self.assertEqual(kb._rank_from_totals([("1", high), ("2", low)])["1"], expected)

    def test_direct_and_rider_reasons(self):
        horses = {"1": {"name": "甲", "jockey": "今", "prev_jockey": "前"},
                  "2": {"name": "乙", "jockey": "前"}, "3": {"name": "丙"}}
        scores = {"1": {"score_5": 63}, "2": {"score_5": 40}, "3": {"score_5": 61}}
        initial = {"甲": "A", "乙": "C", "丙": "A"}
        for locks, rider, reason in (([dict(winner="乙", loser="甲", strength="clear")], "別", "直接対決"),
                                     ([], "前", "前走騎手が他馬に騎乗")):
            horses["2"]["jockey"] = rider
            result = kb.finalize_grades(initial, horses, scores, locks)
            self.assertEqual(result["甲"], "C")
            self.assertEqual(scores["1"]["grade_reasons"], [reason])
            note = kb._grade_summary(result, horses, scores)
            self.assertIn(reason, note)
            self.assertIn("最終評価首位 [3]", note)
