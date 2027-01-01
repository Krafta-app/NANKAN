"""同列は最初の数字の1が複数。事後の隊列や当日分の結果は使わない。"""
from datetime import date, timedelta
from types import SimpleNamespace
import unittest

import keiba_bot as bot
import nankan_duel as duel
import nar_history as nar


class DuelTest(unittest.TestCase):
    day = date(2027, 1, 2)

    def sample(self, ahead=False):
        races, runs = {}, []
        for ago in range(-1 if ahead else 1, 41):
            when = self.day - timedelta(days=ago)
            positions = {i: [i, 1] for i in range(1, 7)}
            if ago % 2:
                positions[2][0] = 1
            race = nar.RaceRow("川崎", when, 1, dist=900, field_size=6,
                               opening=17.4, first_three=29.7, corner_positions=positions)
            races[race.key] = race
            for i in positions:
                runs.append(SimpleNamespace(day=when, place=race.place, horse=f"馬{i}", jockey=f"騎{i}",
                            rank=i, race_key=race.key, rno=1, dist=900, umaban=i, waku=i))
        return nar.NarHistory(races, runs)

    def setUp(self):
        self.horses = {str(i): dict(name=f"馬{i}", jockey=f"騎{i}") for i in range(1, 7)}

    def features(self, ahead=False):
        return duel.inputs(self.sample(ahead), self.day.toordinal(), "川崎", 900, self.horses)

    def test_previous_days_and_first_number_only(self):
        row, vectors, riders = self.features()
        self.assertEqual((row, vectors, riders), self.features(True))
        self.assertEqual(row[9], .5)
        self.assertEqual(riders["1"]["n"], 38)
        self.assertEqual(riders["1"]["shared"], 19)
        self.assertEqual(riders["2"]["alone"], 0)
        self.assertEqual(riders["1"]["results"], "単騎 1・1・1着　同列 1・1・1着")
        self.assertFalse(riders["3"]["active"])
        self.assertTrue(all(len(v) == 112 for v in vectors.values()))
        profiles = duel.predict(vectors, riders)
        for p in profiles.values():
            self.assertTrue(0 < p["solo"] + p["joint"] < 1)

    def test_no_old_format_or_missing_as_solo(self):
        self.assertIsNone(duel.inputs(self.sample(), duel.START, "川崎", 900, self.horses))
        self.assertEqual(duel.lead_results([(1, 1, 0), (2, 0, 1)]), "")
        self.assertFalse(duel._has_lead([(1, 0), (2, 2), (3, 4), (4, 1)]))
        self.horses["2"]["scratched"] = True
        _, _, riders = self.features()
        self.assertNotIn("2", riders)
        self.assertFalse(riders["1"]["active"])
        self.horses["1"]["scratched"] = True
        self.assertIsNone(self.features())

    def test_conditional_rates(self):
        p = dict(alone=3, shared=4, active=True, n=11)
        self.assertFalse(duel.rider_note(p))
        p["n"] = 12
        self.assertIn("単騎25%・同列33%・2番手以下42%", duel.rider_note(p))
        p["active"] = False
        self.assertFalse(duel.rider_note(p))

    def test_rider_signal_does_not_change_order(self):
        order = list("123")
        rows = {u: dict(alone=10, shared=20, n=100, active=True, solo=.1, joint=.3) for u in order}
        def chance():
            return duel.assess([.5]*12, rows, order, {}, {"h": {}})[0]
        initial = chance()
        rows["2"]["shared"] += 10
        self.assertGreater(chance(), initial)
        rows["2"]["alone"] += 20
        self.assertLess(chance(), initial)
        self.assertEqual(order, list("123"))

    def test_group_and_legend(self):
        field = [dict(umaban=u, est_pos=i) for i, u in enumerate("4123", 1)]
        for count, expected, legend in [(2, "1,4 2,3", "同列候補"), (1, "4 1,2 3", "番手")]:
            field[0]["duel_size"] = count
            self.assertEqual(bot._corner_columns(field), expected)
            shape = duel.shape_line({"tie": .65 if count == 2 else .40})
            html, body = bot._formation_figure(shape + "\nハナ候補は④。\n番手候補は①。\n◆隊列図（内から外） " + expected)
            self.assertIn(legend + " ①", html)
            self.assertIn(shape, body)


if __name__ == "__main__":
    unittest.main()
