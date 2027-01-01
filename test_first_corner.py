"""初角の記録を逃げ率と切り分ける回帰テスト。"""
from datetime import date
from unittest import TestCase
from unittest.mock import patch
import nar_history as nar
import rider_rates as rates


class InitialCornerTests(TestCase):
    target = date(2027, 1, 2)

    def _history(self, start='向正面', first='３角', order='5,4,3,2,1'):
        race = dict(競馬場='川崎', 競走年月日='20270101', レース番号='1', 距離='900', 頭数='5',
                    コーナー名称1=start, コーナー通過順1='1,2,3,4,5',
                    コーナー名称2=first, コーナー通過順2=order,
                    コーナー名称3='４角', コーナー通過順3='1,2,3,4,5')
        horse = dict(競馬場='川崎', 競走年月日='20270101', レース番号='1', 馬番='1',
                     馬名='テスト', 着順='1', 騎手名='甲')
        with patch.object(nar, '_load_bytes', return_value=b''), \
             patch.object(nar, '_read_csv_rows', side_effect=[[race], [horse]]):
            return nar._build({'202701': {}})

    def _conditions(self, h, **extra):
        r = dict(place='川崎', date='27.1.1', dist='900', gate_no=1, pas='1-2-3', rank=1)
        r.update(extra)
        return rates.conditions([r], self.target, h, 'テスト')

    def test_previous_run_and_card_lookup_agree(self):
        h = self._history()
        self.assertEqual(rates.conditions(h.runs, self.target, h), (True, False))
        self.assertEqual(self._conditions(h), (True, False))
        self.assertEqual(self._conditions(h, gate_no=3), (True, None))
        self.assertEqual(self._conditions(h, date='27.1.2'), (None, None))

    def test_straight_and_stands_not_corners(self):
        h = self._history('スタンド前', '１周３角')
        self.assertEqual(self._conditions(h), (True, False))
        self.assertEqual(self._conditions(self._history('１角', '２角')), (True, True))

    def test_missing_first_corner_does_not_borrow_the_next(self):
        for order in ('', '5,4,3,2'):
            h = self._history(order=order)
            self.assertEqual(self._conditions(h), (True, None))
            self.assertEqual(rates.conditions(h.runs, self.target, h), (True, None))

    def test_legacy_records_need_three_positions_at_kawasaki_900(self):
        self.assertEqual(self._conditions(None, pas='1-5-2'), (True, False))
        self.assertEqual(self._conditions(None, pas='1-2'), (True, None))
        self.assertEqual(self._conditions(None, place='門別'), (True, None))

    def test_jan1_supplement_preserves_opponent_columns(self):
        from pathlib import Path
        from relative_opponents import _cards
        daily = Path(__file__).resolve().parent / 'data/nar_csv/daily'
        with patch.object(nar, '_candidate_sources', return_value=[daily]):
            src = {k: b for k, b in nar._collect_sources().items() if '20270101_kawasaki' in k}
        self.assertTrue(src)
        rows = list(_cards(date(2027, 1, 1), self.target, src))
        self.assertEqual((len(rows), sum(len(r[-1]) for _, r in rows)), (12, 139))
