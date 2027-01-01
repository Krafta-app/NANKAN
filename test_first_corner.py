"""逃げも先行も保存された通過順の最初の数字にそろえる。"""
from datetime import date
from unittest import TestCase
from unittest.mock import patch
import nar_history as nar
import rider_rates as rates


class FirstPositionTests(TestCase):
    target = date(2027, 1, 2)

    def test_first_number_including_kawasaki_900(self):
        for dist in (900, 1400, 2000):
            for pas, expected in [('6-3-6', (False, False)), ('3-5-5', (False, True)),
                                  ('1-6-3', (True, True)), ('4-1-2', (False, False)),
                                  ('-1-2', (None, None))]:
                with self.subTest(dist=dist, pas=pas):
                    row = dict(place='川崎', date='27.1.1', dist=dist, pas=pas, rank=1)
                    self.assertEqual(rates.conditions([row], self.target), expected)

    def test_rider_sample_counts_use_first_number(self):
        from types import SimpleNamespace
        def start(day, pas):
            return SimpleNamespace(day=date(2026, 12, day), place='川崎', dist=900, pas=pas,
                                   rank=1, pop=1, field_size=9, jockey='甲', birth=None)
        class History:
            by_horse = {'馬A': [start(30, '6-2-2'), start(10, '3-5-5')],
                        '馬B': [start(30, '1-5-5'), start(10, '1-6-3')],
                        '馬C': [start(30, '2-1-1'), start(10, '6-3-6')]}
        self.assertEqual(list(rates._summary(History(), self.target)[2]), [1, 1, 2, 1])

    def test_jan1_supplement_preserves_opponent_columns(self):
        from pathlib import Path
        from relative_opponents import _cards
        daily = Path(__file__).resolve().parent / 'data/nar_csv/daily'
        with patch.object(nar, '_candidate_sources', return_value=[daily]):
            src = {k: b for k, b in nar._collect_sources().items() if '20270101_kawasaki' in k}
        self.assertTrue(src)
        rows = list(_cards(date(2027, 1, 1), self.target, src))
        self.assertEqual((len(rows), sum(len(r[-1]) for _, r in rows)), (12, 139))
