"""南関で、最初の通過位置を前走の位置別に比べたときの表示。"""
from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import patch

import keiba_bot as kb
import nar_history as history
import pace_intent as pace
import rider_rates as rates


class RiderTrendTests(TestCase):
    day = date(2027, 1, 2)

    def apply(self, horses):
        table = {'笹川翼': [[100, 4, 93], [183, 67, 52]], '甲': [[11, 1, 5], [20, 3, 4]]}
        rider_data = ({'笹川翼': [20, 8, 100, 60], '甲': [11, 10, 20, 5]}, {'笹川翼': 120, '甲': 31},
                      [100, 35, 1000, 550], '2026.07.06〜2027.01.01')
        with patch.object(pace, 'profiles', return_value=(table, [[1000, 70, 800], [1000, 300, 400]])), \
             patch.object(history, 'get_history', return_value=None), \
             patch.object(rates, '_summary', return_value=rider_data):
            pace.apply_rider_profiles(horses, self.day)

    def test_both_rates_appear_even_if_only_one_applies(self):
        horses = {'1': dict(jockey='笹川翼', hist=[dict(date='26.11.4', pas='2-5')]),
                  '2': dict(jockey='笹川翼', hist=[dict(date='26.11.4', pas='4-1'),
                                                dict(date='26.10.5', pas='1-2', rank=2, pop=3)])}
        self.apply(horses)
        self.assertEqual(horses['1']['rider_trend'],
                         '先行傾向　笹川翼｜逃げ 40.0%（8/20走） 平均35.0% 対象外'
                         '｜初角先行 60.0%（60/100走） 平均55.0% 該当｜2026.07.06〜2027.01.01')
        self.assertIn('｜逃げ 40.0%（8/20走） 平均35.0% 該当｜初角先行 60.0%（60/100走） 平均55.0% 対象外',
                      horses['2']['rider_trend'])
        self.assertAlmostEqual(horses['1']['early_rider_rates'][1], (131 - 183 * .6) / (183 + 35))
        self.assertEqual(horses['1']['rider_rates']['lead']['delta'], 0)
        self.assertAlmostEqual(horses['1']['rider_rates']['front']['delta'], (60 - 55) / 135)
        self.assertAlmostEqual(horses['2']['rider_rates']['lead']['delta'], 1 / 55)
        self.assertEqual(horses['2']['rider_rates']['front']['delta'], 0)

    def test_sparse_rides_and_missing_position(self):
        x = {'1': dict(jockey='甲', hist=[dict(date='2026.11.14', pas='1-1', rank=1)])}
        self.apply(x)
        self.assertIn('逃げ 90.9%（10/11走）', x['1']['rider_trend'])
        self.assertEqual(x['1']['rider_rates']['lead']['delta'], 0)
        self.assertIn('early_rider', x['1'])
        x['1']['hist'] = [None, dict(date='26.11.4', pas='1-2', rank=2, pop=2)]
        self.apply(x)
        self.assertEqual(x['1']['rider_trend'].count('不明'), 2)
        self.assertNotIn('early_rider', x['1'])
        self.assertNotIn('early_rider_rates', x['1'])
        x['1']['jockey'] = '不詳'
        self.apply(x)
        self.assertIn('逃げ —（0/0走） 平均35.0% 不明', x['1']['rider_trend'])
        self.assertIn('先行 —（0/0走） 平均55.0% 不明', x['1']['rider_trend'])

    def test_escape_requires_first_record_and_strict_finish(self):
        def flags(rank, pop, pas='1-1', days=10):
            row = dict(date=self.day - timedelta(days=days), pas=pas, rank=rank, pop=pop)
            return rates.conditions([row], self.day)
        self.assertEqual(flags(1, None), (True, True))
        self.assertEqual(flags(2, 3), (True, True))
        self.assertEqual(flags(2, 2), (False, True))
        self.assertEqual(flags(2, None), (None, True))
        self.assertEqual(flags(3, 10), (False, True))
        self.assertEqual(flags(1, 1, '3-1'), (False, True))
        self.assertEqual(flags(1, 1, '4-1'), (False, False))
        self.assertEqual(flags(1, 1, '-1'), (None, None))
        self.assertEqual(flags(1, 1, days=180), (True, True))
        for gap in (181, 0, -1):
            self.assertEqual(flags(1, 1, days=gap), (None, None))

    def test_only_three_actual_starts_and_latest_position_count(self):
        last = [dict(pas='5-1', date='2026.12.20', rank=4), dict(pas='', date='26.12.10', rank=3),
                dict(pas='3-1', date='26.11.20', rank=1), dict(pas='1-2', date='26.10.19', rank=1)]
        self.assertEqual(rates.conditions(last, self.day), (None, False))
        self.assertEqual(rates.conditions(last[1:], self.day), (True, None))
        self.assertEqual(rates.conditions([dict(text='出走取消')] + last[2:], self.day), (True, True))

    def test_next_ride_uses_current_jockey_and_excludes_today(self):
        def run(horse, days, jockey, pos, rank=1, pop=1):
            return history.RunRow('川崎', self.day - timedelta(days=days), 1, 1, 1,
                                  horse, '牡', 3, jockey, '乙', '', 55, 460, 0, rank,
                                  82.5, 39.0, pop, pas=str(pos))
        rows = [run('ア', 40, '旧', 1, 2, 4), run('ア', 20, '新', 4), run('ア', 10, '新', 1),
                run('ア', 5, '新', ''), run('ア', 0, '新', 1), run('ア', -1, '新', 1),
                run('イ', 181, '旧', 3), run('イ', 180, '新', 3),
                run('ウ', 181, '旧', 1), run('ウ', 20, '別', 1)]
        card = dict(jockey='新', hist=[dict(date='26.12.25', pas='1-1', rank=1)])
        r = rates.for_horse(card, self.day, history.NarHistory({}, rows))
        self.assertEqual((r['lead']['hit'], r['lead']['n']), (1, 2))
        self.assertEqual((r['front']['hit'], r['front']['n']), (1, 2))
        self.assertAlmostEqual(r['lead']['mean'], 2 / 3)
        self.assertAlmostEqual(r['front']['mean'], 2 / 3)
        self.assertEqual(r['period'], '2026.07.06〜2026.12.23')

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
        horses = {'1': dict(jockey='笹川翼', hist=[dict(date='26.12.10', pas='1-3', rank=2, pop=3)]),
                  '2': dict(jockey='甲', hist=[])}
        self.apply(horses)
        predictions = [dict(umaban='1', name='い', est_pos=1), dict(umaban='2', name='ろ', est_pos=2)]
        lines = kb._pace_position_lines(predictions, horses, {}, 2)
        self.assertIn('\n[[SMALL]]先行傾向　笹川翼｜逃げ 40.0%', lines[0])
        self.assertIn('\n[[SMALL]]馬の序盤　1番手', lines[0])
        self.assertNotIn('4番手以下', lines[0])
        self.assertIn('\n[[SMALL]]先行傾向　甲｜逃げ 90.9%', lines[1])
        self.assertEqual(lines[1].count('不明'), 2)

    def test_kawasaki_900_straight_is_not_corner(self):
        # 1頭目は向正面で先頭、3角では5番手。2頭目は向正面6番手から3角3番手。
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            head = "競馬場,競走年月日,レース番号,"
            key = "川崎,20261215,2,"
            (folder/"202612_racelist.csv").write_text(head+"距離,頭数,コーナー名称1,コーナー通過順1,コーナー名称2,コーナー通過順2\n"
                +key+'900,6,向正面,"1,3,4,5,6,2",３角,"5,6,2,3,1,4"\n',encoding="utf-8")
            (folder/"202612_horselist.csv").write_text(head+"馬番,馬名,着順,人気,騎手名\n"
                +key+"1,甲,1,1,あ\n"+key+"2,乙,4,4,い\n",encoding="utf-8")
            with patch.object(history, "_candidate_sources", return_value=[folder]):
                h=history._build(history._collect_sources())
            race=h.race('川崎',date(2026,12,15),2)
            self.assertEqual(race.first_corner[1],5)
            self.assertEqual(race.first_corner[2],3)
            self.assertEqual(rates.conditions(h.by_horse["甲"],self.day,h), (True,False))
            self.assertEqual(rates.conditions(h.by_horse["乙"],self.day,h), (False,True))
            last=dict(date="26.12.15",pas="6-3-6",dist=900,place="川崎",gate_no=2,rank=4)
            self.assertEqual(rates.conditions([last],self.day,h,"乙"),(False,True))
            self.assertEqual(rates.conditions([{**last,'gate_no':3}],self.day,h,"乙"),(False,None))
            self.assertEqual(rates.conditions([{**last,'place':'門別'}],self.day,h,"乙"),(False,None))
            self.assertEqual(rates.conditions([{**last,'pas':'6-3'}],self.day),(False,None))
