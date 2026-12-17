from datetime import datetime
from unittest import TestCase
from unittest.mock import patch
import json
import exchange_race as ex
import training_input
import keiba_bot as kb


DAY = datetime(2026, 12, 16)
TRAIN = "今走調教：12/5 門別坂 良 35.6 23.9 12.4\n今走調教：12/12 門別坂 良 36.6 23.6 11.7"


class ExchangeTests(TestCase):
    def test_field(self):
        local = {"name": "[北]道営馬", "trainer_affiliation": "北海道", "jockey": "中央騎手",
                 "hist": [{"place": "東京"}]}
        central = {"name": "無印", "trainer_affiliation": "（ＪＲＡ）", "jockey": "地方騎手"}
        self.assertTrue(ex.mixed({"1": local, "2": central}))
        self.assertTrue(ex.mixed({"1": local, "2": {"name": "［Ｊ］中央"}}))
        self.assertFalse(ex.mixed({"1": local, "2": dict(central, scratched=True)}))
        self.assertFalse(ex.mixed({"1": central, "2": {"name": "[J]中央"}}))
        self.assertFalse(ex.mixed({"1": local, "2": {"name": "地元馬"}}))
        self.assertFalse(ex.is_central(dict(local, name="[J]転入")))

    def test_workout(self):
        self.assertEqual(ex.workout(TRAIN, DAY)["points"], 5)
        self.assertEqual(ex.extra(dict(exchange_workout=ex.workout(TRAIN, DAY),
                                       score_chokyo_top=3, score_chokyo_best=1)), 1)
        self.assertFalse(ex.workout(TRAIN.replace("今走", "前走"), DAY))
        for date in ("11/15", "12/17", "12/16", "2/30"):
            self.assertFalse(ex.workout(f"今走調教：{date} 門別坂 35.0 23.4 11.3", DAY))
        for course in ("栗東坂路", "美坂", "栗ＣＷ", "美浦Ｗ", "門別内"):
            self.assertGreaterEqual(ex.workout(f"今走調教：12/12 {course} 良 36.5 11.2", DAY)["points"], 4)
        self.assertFalse(ex.workout("今走調教：12/12 栗坂 39.1 12.9 / 併せ 11.1", DAY))
        self.assertTrue(ex.workout("今走調教：12/29 美坂 12.1", datetime(2027,1,4)))

    def test_slope_last_furlong_cutoffs(self):
        for course, expected in (("栗東坂路", (4, 2, 2, 0)), ("美浦坂路", (4, 4, 2, 0))):
            for time, points in zip(("12.0", "12.1", "12.2", "12.3"), expected):
                with self.subTest(course=course, time=time):
                    result = ex.workout(f"今走調教：12/12 {course} 馬なり 40.0 {time}", DAY)
                    self.assertEqual(result.get("points", 0), points)

    def test_csv_and_storage(self):
        for name in ("[J]中央", "[北]道営"):
            raw = training_input.template([dict(date="20261216", place_name="川崎", race_num=11,
                uma_ids_json=json.dumps({name: "123"}))]).decode("utf-8-sig")
            self.assertIn(name, raw)
            row = training_input.parse_csv(raw.replace(",,,,,,", ",20261212,門別坂路,,36.6,11.7,単走").encode())[0]
            self.assertEqual(kb._parse_training_line_full(row["line_text"])["course"], "門別坂")
            self.assertEqual(ex.workout(row["line_text"], DAY)["points"], 4)

    def test_form(self):
        history = [dict(date="26.12.16", surface="ダ", rank=10, field_size=10),
                   dict(date="26.12.1", surface="芝", rank=10, field_size=10),
                   dict(date="26.11.1", surface="ダ", rank=1, field_size=10)]
        self.assertEqual(ex.dirt_form(history, DAY, kb.parse_date), .75)

    def test_score_rebuild(self):
        h = {"1": {"name": "[北]甲", "hist": []}, "2": {"name": "乙", "hist": [], "trainer_affiliation":"JRA"}}
        times = {"1": TRAIN}
        with patch.object(kb, "calculate_common_speed_indices", return_value={"1":{"index":90},"2":{"index":100}}):
            for mixed in [True, False]:
                h["2"]["trainer_affiliation"] = "JRA" if mixed else "浦和"
                scores = kb.calculate_horse_scores(h, times, "川崎", "1600", True, "2歳", 11, is_newcomer=True)[0]
                total = kb._deterministic_total(scores["1"])
                details, grades = kb.format_deterministic_evaluation(h, times, scores, {})
                summary = kb.build_evaluation_list(grades, h, scores)
                self.assertEqual(total, kb._deterministic_total(scores["1"]))
                self.assertEqual("調教相手候補 [1]" in summary, mixed)
                self.assertEqual("共通速度" in details, mixed)
                self.assertEqual("【交流調教】" in details, mixed)
