import unittest
import keiba_bot as kb


class MiddleGradeTest(unittest.TestCase):
    def setUp(self):
        self.points = dict(zip("甲乙丙丁戊己庚辛壬癸", [62,60,58,55,53,53,51,50,49,22]))
        self.grades = kb._rank_from_totals(list(self.points.items()))
        self.power = dict(zip(self.points, [1,2,3,4,6,6,6,7,10,15]))

    def test_boundary_and_tied_fifth(self):
        for place in ("川崎","浦和"):
            new = kb.calibrate_middle_grades(place,self.grades,self.points,self.power)
            self.assertEqual(new, dict(self.grades, 庚="C", 壬="B"))
            self.assertEqual(self.grades["庚"], "B")
            self.assertEqual(self.grades["壬"], "C")

    def test_preserve_previous_adjustments(self):
        grades = dict(self.grades, 辛="C", 壬="D")
        self.assertEqual(kb.calibrate_middle_grades("川崎",grades,self.points,{"辛":15,"壬":15}), grades)
        for place in ("大井","船橋",None):
            self.assertEqual(kb.calibrate_middle_grades(place,grades,self.points,self.power), grades)

    def test_final_and_missing_current_power(self):
        horses = {str(i):dict(name=name, power=f"P:{self.power[name]}")
                  for i,name in enumerate(self.points,1)}
        scores = {u:dict(score_5=self.points[h["name"]]) for u,h in horses.items()}
        horses["9"]["power"] = "P:不明(前P:15)"
        self.assertEqual(kb.finalize_grades(self.grades,horses,scores,[],"浦和"),
                         dict(self.grades, 庚="C"))
        horses["9"]["power"] = "P:10"
        self.assertEqual(kb.finalize_grades(self.grades,horses,scores,[],"川崎"),
                         dict(self.grades, 庚="C", 壬="B"))
        self.assertEqual(scores["9"]["grade_reasons"], ["騎手P10以上"])
        scores["1"]["jockey_p_enabled"] = False
        self.assertEqual(kb.finalize_grades(self.grades,horses,scores,[],"川崎"), self.grades)


class StrictEGradeTest(unittest.TestCase):
    def test_cutoffs_and_missing(self):
        grades = dict.fromkeys(range(10), "E")
        grades[9] = "D"
        points = dict.fromkeys(grades, 15)
        points[1] = 21
        powers = {0:3, 1:3, 2:4, 3:0, 4:-1, 9:0}
        result = kb.restrict_e_grades(grades, points, powers)
        self.assertEqual([i for i,g in result.items() if g=="E"], [0,3])
        self.assertEqual(grades[1],"E")
        for m in (grades, {i:"E" for i in range(9)}):
            self.assertNotIn("E", kb.restrict_e_grades(m, dict.fromkeys(range(9),10), powers).values())

    def test_existing_rescue_and_exchange(self):
        horses = {str(i):dict(name=f"馬{i}",power="P:3") for i in range(10)}
        scores = {i:dict(score_5=70 if i=="0" else 14) for i in horses}
        grades = kb._rank_from_totals([(h["name"],scores[i]["score_5"]) for i,h in horses.items()])
        scores["1"]["common_speed_rank"] = 3
        final = kb.finalize_grades(grades,horses,scores,[],"浦和")
        self.assertEqual(final["馬1"], "D")
        self.assertEqual(final["馬2"], "E")
        scores["2"]["jockey_p_enabled"] = False
        self.assertNotIn("E",kb.finalize_grades(grades,horses,scores,[],"浦和").values())

    def test_low_power_extension(self):
        grades = dict.fromkeys(range(10), "E")
        points = dict.fromkeys(grades, 20)
        points[3] = 16
        points[4] = 21
        points[5] = 15
        p = {0:0, 1:1, 2:2, 3:3, 4:1, 5:3}
        new = kb.restrict_e_grades(grades, points, p)
        self.assertEqual([i for i in new if new[i] == "E"], [0,1,5])


class DebutGradeTest(unittest.TestCase):
    def test_title_and_ties(self):
        for title in ("スパーキングデビュー２歳", "ドリームチャレンジ２歳新馬ア", "デビュー戦"):
            self.assertTrue(kb.is_debut_race(title))
        for title in ("浦和デビュー選抜馬", "川崎所属デビュー馬未勝利", "船橋デビュー馬限定未勝利選抜馬２歳", "２歳(二)"):
            self.assertFalse(kb.is_debut_race(title))
        self.assertEqual(list(kb.debut_grades(dict(enumerate([45,45,44,40,40,35,30,25]))).values()),
                         list("AAABBCCD"))

    def test_debut_threshold_is_absolute(self):
        grades = kb.debut_grades(dict(enumerate([81,60,60,59,58,55,54,51])))
        self.assertEqual(list(grades.values()), list('SSSBBCCD'))
        self.assertEqual(kb.debut_grades({1:59,2:20,3:17})[1], 'A')

    def test_debut_route_only(self):
        horses = {str(i):dict(name=f"馬{i}") for i in range(8)}
        scores = {u:dict(score_5=45-int(u)) for u in horses}
        grades = {h["name"]:"A" for h in horses.values()}
        for title, expected in [("浦和デビュー選抜馬","AAAAAAAA"), ("２歳新馬","AAABBCCD")]:
            actual = kb.finalize_grades(grades,horses,scores,[],"浦和",title)
            self.assertEqual(list(actual.values()),list(expected))


class RelaxedETest(unittest.TestCase):
    def test_limits(self):
        grades = dict.fromkeys(range(10), "E")
        grades[9] = "D"
        scores = dict(enumerate([10,11,10,30,31,30,30,30,30,10]))
        powers = dict(enumerate([6,6,7,3,3,4,3,3,3,1]))
        starts = {i: [(6,4)] * 3 for i in grades}
        starts[6].pop()
        starts[7][0] = (6,3)
        starts[8][2] = (5,4)
        result = kb.restrict_e_grades(grades, scores, powers, starts)
        self.assertEqual([i for i in grades if result[i] == "E"], [0,3])
