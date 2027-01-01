import unittest

import duel_grades as dg


class TestDuelGrades(unittest.TestCase):
    def setUp(self):
        self.h = {str(i): dict(name=f"馬{i}", tactic_rank=i, tactic_place=.62,
                              review_d=(1400, [[1, 3, 10, 2]], 0, .65), form_estimate=.7,
                              hist=[dict(field_size=10, rank=2, pop=3)] * 3,
                              rider_rates=dict(front=dict(delta=-.05, active=True, n=24)),
                              duel_profile=dict(solo=.08, joint=.22, tie=.62))
                  for i in range(1, 11)}
        self.s = {u: dict(days_since_start=22, jockey_p_base=7, grade_kind="通常戦")
                  for u in self.h}
        self.names = {u: v['name'] for u, v in self.h.items()}
        self.points = {u: 52 for u in self.h}
        self.g = dict(zip(self.names.values(), "BABDSCCDEB"))
        self.h['2']['form_estimate'] = .3
        self.h['3']['duel_profile']['joint'] = .4

    def apply(self, locks=(), place="大井"):
        return dg.apply(self.g, self.h, self.s, self.names, self.points, locks, place)

    def test_kawasaki_keeps_upper_grades(self):
        self.assertEqual(self.apply(place="川崎"), {**self.g, "馬4": "C", "馬8": "C"})
        self.assertEqual(self.apply(place="中山"), self.g)

    def test_swap_boundaries_only(self):
        results = self.apply()
        self.assertEqual(results, {**self.g, "馬1": "A", "馬2": "B", "馬4": "C", "馬8": "C"})
        self.assertTrue(all(sc["sab_note"].startswith("展開判定") for sc in self.s.values()
                            if sc.get("sab_note")))
        self.assertEqual(self.g["馬1"], "B")
        self.assertEqual(set(self.points.values()), {52})

    def test_no_rider_demotion_if_not_applicable_or_few_rides(self):
        for active, n in ((False, 100), (True, 11)):
            self.h['2']['rider_rates']['front'].update(active=active, n=n)
            self.assertEqual(self.apply()["馬2"], "A")

    def test_missing_ambiguous_and_scratched(self):
        self.h["1"]["duel_profile"] = None
        self.h["2"]["tactic_place"] = 0
        self.h["4"]["scratched"] = True
        self.h["8"]["duel_profile"]["tie"] = float("nan")
        self.assertEqual(self.apply(), self.g)

    def test_preserve_other_decisions(self):
        self.s["1"]["grade_reasons"] = ["直接対決"]
        self.s["2"]["kawasaki_note"] = "専用ルール"
        self.s["4"]["grade_kind"] = "新馬戦"
        self.s["8"]["sab_note"] = "既存理由"
        self.assertEqual(self.apply(), self.g)

    def test_protect_order_and_existing_sab(self):
        results = self.apply([dict(winner="馬2", loser="馬1", strength="strong")])
        self.assertEqual(results['馬2'], 'A')
        self.assertEqual(results['馬1'], 'B')
        self.assertEqual({n for n,v in results.items() if v in "SAB"},
                         {n for n,v in self.g.items() if v in "SAB"})
        self.assertEqual({n for n,v in results.items() if v in "SE"},
                         {n for n,v in self.g.items() if v in "SE"})


if __name__ == "__main__":
    unittest.main()
