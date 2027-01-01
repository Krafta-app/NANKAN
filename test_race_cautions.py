import unittest

import keiba_bot as kb
from race_confidence import coverage, race_cautions


class RaceCautionTest(unittest.TestCase):
    def test_opponent_caution_uses_coverage_only(self):
        low = coverage([("S", 80, 8, None)] + [("D", 35, 2, None)] * 11)
        for place, label in (("大井", "三連複見送り候補"), ("浦和", "相手難")):
            self.assertEqual(race_cautions(place, low), [label + "（12頭以上・B以上のカバー度低）"])
        self.assertEqual(race_cautions("川崎", low), [])
        self.assertEqual(race_cautions("大井", None), [])
        short = coverage([("A", 66, 4, None)] + [("C", 40, 9, None)] * 10)
        self.assertEqual(race_cautions("浦和", short), [])

    def test_high_coverage_does_not_imply_a_winner(self):
        horses = {str(i): dict(name=name) for i, name in enumerate("甲乙丙丁", 1)}
        grades = dict(zip("甲乙丙丁", "ABBB"))
        for points in ((62, 54, 53, 52), (62, 62, 53, 52), (62, 85, 53, 52)):
            scores = {u: dict(score_5=p) for u, p in zip(horses, points)}
            text = kb.build_evaluation_list(grades, horses, scores, "大井")
            self.assertIn("S〜B評価　計4頭（S0・A1・B3）", text)
            self.assertNotRegex(text, "最高点|軸再考|点差|首位")
            self.assertIn("予想判断　1着固定注意（B以上の層が厚い）", text)
            self.assertNotIn("予想判断", kb.build_evaluation_list(grades, horses, scores, "船橋"))
        self.assertNotIn("予想判断", kb.build_evaluation_list(grades, horses, {}, "大井"))
