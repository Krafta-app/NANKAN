import unittest

from bs4 import BeautifulSoup

import keiba_bot as kb


class RideStyleTests(unittest.TestCase):
    def test_wins_and_seconds_ahead_of_popularity_only(self):
        for rank, pop, shown in [(1, 1, True), (1, None, True), (1, 4, True),
                                 (2, 3, True), (2, 2, False), (2, 1, False),
                                 (2, None, False), (3, 12, False), (None, 7, False)]:
            with self.subTest(rank=rank, pop=pop):
                labels = kb._good_ride_labels([dict(rank=rank, pop=pop, pas="1-1-1")])
                self.assertEqual(labels, ["◎逃げ"] if shown else [])

    def test_styles_use_each_past_draw_in_recent_order(self):
        runs = [
            dict(rank=2, pop=9, pas="3-3-2-2", field_size=12, gate_no=11),
            dict(rank=1, pas="4-2-2", frame="6"),
            dict(rank=1, pas="1-1", frame=8),
            dict(rank=1, pas="10-9-8-6", field_size=12, gate_no=8),
            dict(rank=1, pas="6-5-4-3", frame=4),
            dict(rank=1, pas="5-5-5", from_csv=True),
        ]
        self.assertEqual(kb._good_ride_labels(runs), ["◎外枠先行", "◎外枠逃げ", "◎追込", "◎まくり"])
        self.assertEqual(kb._good_ride_labels(runs[5:]), ["◎差し"])

    def test_no_guess_for_unknown_or_invalid_positions(self):
        self.assertEqual(kb._good_ride_labels(None), [])
        for pas in ("", None, "-", "0-0", "11-9", "3F 40.1"):
            self.assertEqual(kb._good_ride_labels([dict(rank=1, pas=pas, field_size=10)]), [])
        self.assertEqual(kb._good_ride_labels([dict(rank=1, pas="1-1", text="能試")]), [])

    def test_text_and_both_html_views_keep_horse_marks_and_scores_separate(self):
        horses = {
            "1": dict(name="テスト", hist=[dict(rank=1, pop=1, pas="1-1"),
                                         dict(rank=2, pop=3, pas="2-3", frame=7)]),
            "2": dict(name="テスト二", hist=[dict(rank=2, pop=2, pas="1-1")]),
        }
        text, grades = kb.format_deterministic_evaluation(horses, {}, {"1": {}, "2": {}}, {"1": "◎順調"})
        text = kb._apply_final_grades_to_ai_detail(text, grades)
        self.assertIn("【好走時】◎逃げ　◎外枠先行\n「◎順調」", text)
        self.assertEqual(text.count("【好走時】"), 1)
        self.assertEqual(kb._grades_from_ai_detail_totals(text), grades)
        single = kb.generate_html_output("2027", "01", "01", "川崎", 1, "", "", "", "", text, "")
        combined = kb.generate_combined_html("2027", "01", "01", "川崎", {1: "【出走馬分析】\n" + text})
        for page in (single, combined):
            soup = BeautifulSoup(page, "html.parser")
            first, second = soup.select(".horse-header")
            self.assertEqual(first.select_one(".mark-btn")["data-uma"], "1")
            self.assertEqual([tag.text for tag in first.find_next_sibling().select("strong")],
                             ["◎逃げ", "◎外枠先行"])
            self.assertEqual(len(soup.select(".ride-styles")), 1)
            self.assertIn("jockey-line", second.find_next_sibling()["class"])
            self.assertIn("「◎順調」", soup.get_text())
