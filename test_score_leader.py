import unittest

from bs4 import BeautifulSoup
import keiba_bot as kb


class GradeSummaryTests(unittest.TestCase):
    def test_display_only_counts_active_final_grades(self):
        horses = {"2": {"name": "甲"}, "3": {"name": "乙"},
                  "14": {"name": "丙"}, "15": {"name": "丁", "scratched": True}}
        grades = dict(zip("甲乙丙丁", "ABBS"))
        scores = {u: {"score_5": p} for u, p in zip(horses, (60, 52, 51, 80))}
        for field in (scores, None, {"2": scores["2"]}):
            lines = kb.build_evaluation_list(grades, horses, field).splitlines()
            self.assertEqual(lines[:2], ["【総合評価】  A[2]  B[3][14]", "S〜B評価　計3頭（S0・A1・B2）"])
            self.assertNotRegex(" ".join(lines), r"最高点|首位|点差|3着内候補|\[15\]")

    def test_all_b_and_no_upper_grades(self):
        horses = {str(i): dict(name=name) for i, name in enumerate("甲乙丙", 1)}
        scores = {u: dict(score_5=58, grade_kind="通常戦") for u in horses}
        for final, count in (("BBB", 3), ("CCC", 0)):
            text = kb.build_evaluation_list(dict(zip("甲乙丙", final)), horses, scores)
            self.assertIn(f"S〜B評価　計{count}頭（S0・A0・B{count}）", text)
            self.assertIn("軸候補なし　S・A評価なし", text)

    def test_saved_evaluations_and_html_keep_grades_and_training(self):
        old = ("【総合評価】  S[1]  A[2]  B[3][4]  C[5]\n最高点 [5]旧馬名 78点（次点と1点差）\n"
               "3着内候補　[5][2][1]（総合点順）\n最終評価首位 [1]\n"
               "予想判断　軸再考（最高点馬がB以下）／相手難（12頭以上・B以上のカバー度低）\n"
               "D評価再確認　[2]テスト（首位と2点差）\n🕰️： [3](川崎37.1)")
        cleaned = kb._saved_evaluation(old)
        self.assertEqual(kb._saved_evaluation(cleaned), cleaned)
        self.assertEqual(cleaned.splitlines()[1], "S〜B評価　計4頭（S1・A1・B2）")
        single = kb.generate_html_output("2027", "01", "02", "川崎", 1, "", "", old, "", "", "")
        full = kb.generate_combined_html("2027", "01", "02", "川崎", {1: old})
        for content in (cleaned, BeautifulSoup(single, "html.parser").get_text(),
                        BeautifulSoup(full, "html.parser").get_text()):
            self.assertIn("相手難", content)
            self.assertIn("川崎37.1", content)
            self.assertIn("計4頭", content)
            self.assertNotRegex(content, "最高点|首位|3着内候補|点差|旧馬名")


class GradePolicyTests(unittest.TestCase):
    def test_individual_score_thresholds(self):
        points = (100, 70, 69, 60, 59, 50, 49, 30, 29, 16, 15, 0)
        expected = dict(zip(points, "SSAABBCCDDEE"))
        for p, grade in expected.items():
            for others in ([], [("他", 100)], [("同点", p)], [("他", 0)]):
                with self.subTest(p=p, others=others):
                    self.assertEqual(kb._rank_from_totals([("判定", p), *others])["判定"], grade)
        self.assertEqual(kb._rank_from_totals([]), {})

    def test_direct_and_rider_reasons(self):
        horses = {"1": {"name": "甲", "jockey": "今", "prev_jockey": "前"},
                  "2": {"name": "乙", "jockey": "前"}, "3": {"name": "丙"}}
        scores = {"1": {"score_5": 63}, "2": {"score_5": 40}, "3": {"score_5": 65}}
        initial = {"甲": "A", "乙": "C", "丙": "A"}
        for locks, rider, reason in (([dict(winner="乙", loser="甲", strength="clear")], "別", "直接対決"),
                                     ([], "前", "前走騎手が他馬に騎乗")):
            horses["2"]["jockey"] = rider
            result = kb.finalize_grades(initial, horses, scores, locks)
            self.assertEqual(result["甲"], "C")
            self.assertEqual(scores["1"]["grade_reasons"], [reason])
            note = kb._grade_summary(result, horses, scores)
            self.assertIn(reason, note)
            self.assertNotIn("最終評価首位", note)
