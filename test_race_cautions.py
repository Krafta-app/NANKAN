import unittest

import keiba_bot as kb
from race_confidence import coverage, race_cautions


class RaceCautionTest(unittest.TestCase):
    def test_axis_and_opponents_are_separate(self):
        low = coverage([("S", 80, 8, None)] + [("D", 35, 2, None)] * 11)
        for place, label in (("大井", "三連複見送り候補"), ("浦和", "相手難")):
            notes = race_cautions(place, low, 5, "S")
            self.assertEqual(len(notes), 1)
            self.assertTrue(notes[0].startswith(label))
            self.assertIn("次点と4点差", race_cautions(place, low, 4, "A")[0])
            self.assertIn("首位同点", race_cautions(place, low, 0, "B")[0])
            self.assertIn("軸再考", race_cautions(place, low, 9, "C")[0])
        self.assertEqual(race_cautions("川崎", low, 0, "A"), [])
        self.assertEqual(race_cautions("大井", None, 0, "A"), [])
        short = coverage([("A", 66, 4, None)] + [("C", 40, 9, None)] * 10)
        self.assertEqual(race_cautions("浦和", short, 5, "A"), [])

    def test_high_coverage_does_not_imply_a_winner(self):
        horses = {str(i): dict(name=name) for i, name in enumerate("甲乙丙丁", 1)}
        scores = {u: dict(score_5=70 - int(u) * 8) for u in horses}
        grades = dict(zip("甲乙丙丁", "ABBB"))
        text = kb.build_evaluation_list(grades, horses, scores, "大井")
        self.assertIn("最高点 [1]甲 62点（次点と8点差）", text)
        self.assertIn("予想判断　1着固定注意（B以上の層が厚い）", text)
        self.assertNotIn("予想判断", kb.build_evaluation_list(grades, horses, scores, "船橋"))
        self.assertNotIn("予想判断", kb.build_evaluation_list(grades, horses, {}, "大井"))
