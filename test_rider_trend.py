"""南関で、最初の通過位置を前走の位置別に比べたときの表示。"""
from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import patch

import keiba_bot as kb
import nar_history as history
import pace_intent as pace


class RiderTrendTests(TestCase):
    day = date(2027, 1, 2)

    def apply(self, horses):
        table = {'笹川翼': [[100, 4, 93], [183, 67, 52]], '甲': [[11, 1, 5], [20, 3, 4]]}
        with patch.object(pace, 'profiles', return_value=(table, [[1000, 70, 800], [1000, 300, 400]])):
            pace.apply_rider_profiles(horses, self.day)

    def test_previous_position_selects_denominator(self):
        horses = {'1': dict(jockey='笹川翼', hist=[dict(pas='2-5')]),
                  '2': dict(jockey='笹川翼', hist=[dict(pas='3-1')])}
        self.apply(horses)
        self.assertEqual(horses['1']['rider_trend'],
                         '先行傾向　笹川翼｜前寄り｜3番手以内71.6%（131/183走）｜平均60.0%'
                         '｜先頭36.6%｜前走1〜2番手｜2026.07.06〜2027.01.01')
        self.assertIn('｜控え寄り｜3番手以内7.0%（7/100走）｜平均20.0%｜先頭4.0%｜前走3番手以下',
                      horses['2']['rider_trend'])
        self.assertAlmostEqual(horses['1']['early_rider_rates'][1], (131 - 183 * .6) / (183 + 35))

    def test_sparse_and_missing_data_are_not_strong_evidence(self):
        x = {'1': dict(jockey='甲', hist=[dict(pas='1-1')])}
        self.apply(x)
        self.assertIn('｜参考｜', x['1']['rider_trend'])
        for history_rows, why in [([{'pas': '4-1'}], '11走のみ'), ([None, {'pas': '1-3'}], '前走の位置不明')]:
            x['1']['hist'] = history_rows
            self.apply(x)
            self.assertIn('｜保留｜', x['1']['rider_trend'])
            self.assertIn(why, x['1']['rider_trend'])
            self.assertNotIn('early_rider', x['1'])
            self.assertNotIn('early_rider_rates', x['1'])
            self.assertNotIn('%', x['1']['rider_trend'])
        self.assertEqual(pace.rider_label(30, .049), '平均並み')

    def test_history_cutoff_and_active_snapshot(self):
        def run(days_back, position):
            return history.RunRow('川崎', self.day - timedelta(days=days_back), 1, 1, 1,
                                  'テスト', '牡', 3, '甲', '乙', '', 55, 460, 0, 1,
                                  82.5, 39.0, 3, pas=str(position))

        rows = [run(181, 3), run(180, 1), run(2, 4), run(0, 1), run(-1, 1)]
        with patch.object(pace.Path, 'exists', return_value=False):
            table, totals = pace._profiles(history.NarHistory({}, rows), self.day)
        self.assertEqual(table.period, '2026.07.06〜2026.12.31')
        self.assertEqual(totals, [[1, 1, 0], [1, 0, 1]])
        self.assertEqual(table['甲'], totals)
        with patch.object(pace.Path, 'exists', return_value=True), patch.object(
                pace.Path, 'read_text', return_value='{"as_of":"2026-12-16","table":{"甲":[[1,0,1],[2,2,0]]}}'):
            snapshot, _ = pace._profiles(history.NarHistory({}, []), self.day)
            self.assertTrue(snapshot.period.endswith('2026.12.15'))
            before, _ = pace._profiles(history.NarHistory({}, []), date(2026, 12, 15))
            self.assertEqual(before, {})

    def test_horse_and_rider_on_separate_lines(self):
        horses = {'1': dict(jockey='笹川翼', hist=[dict(pas='1-3', rank=2)]),
                  '2': dict(jockey='甲', hist=[])}
        self.apply(horses)
        predictions = [dict(umaban='1', name='い', est_pos=1), dict(umaban='2', name='ろ', est_pos=2)]
        lines = kb._pace_position_lines(predictions, horses, {}, 2)
        self.assertIn('\n[[SMALL]]先行傾向　笹川翼｜前寄り｜', lines[0])
        self.assertIn('\n[[SMALL]]馬の序盤　1番手', lines[0])
        self.assertNotIn('4番手以下', lines[0])
        self.assertIn('\n[[SMALL]]先行傾向　甲｜保留｜前走の位置不明', lines[1])
