"""検証時の相対30%を本番の相対表・能力点に適用する回帰テスト。"""
from datetime import date, datetime
import os
import unittest
from unittest.mock import patch

import keiba_bot as kb
import nar_bridge
import relative_opponents as opponents


class RelativeOpponentsTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, NANKAN_RELATIVE_OPPONENTS='1', NANKAN_CSV='1',
                         NANKAN_ALLOCATION='A')
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(opponents._history.cache_clear)
        self.day = date(2027, 1, 1)

    def test_real_snapshot_applies_to_score_table_and_preserves_locks(self):
        # 架空の直接対戦に、元日川崎の馬名を使い年末の状態から補正する。
        names = ['クレバス', 'ポッドデスペア', 'カンノンハヤテ', 'チョコラテ']
        field = {str(i): dict(name=n, hist=[dict(
            pas='2-2-2', rank=i, url='past', place='川崎', dist='1400',
            time=89+1.1*i, date='26.12.1', gate_no=i)])
            for i, n in enumerate(names, 1)}
        field['5'] = dict(name='比較不能', hist=[])
        past = ({n: 89+1.1*i for i, n in enumerate(names, 1)}, '川崎', '1400',
                {n: i for i, n in enumerate(names, 1)}, {}, {})
        with patch.object(kb, 'fetch_race_all_horses', return_value=past), \
             patch.object(opponents.nar_history, '_scan', return_value=()):
            old = kb.calculate_relative_scores(field, '川崎', 1400, 1)
            scores, tiers, html, locks, verdicts = kb.calculate_relative_scores(
                field, '川崎', 1400, 1, target_date=datetime(2027, 1, 1, 13))
        self.assertEqual(old[0], {'1': 50, '2': 40, '3': 25, '4': 15, '5': 20})
        self.assertEqual(scores, {'1': 15, '2': 50, '3': 25, '4': 40, '5': 20})
        self.assertEqual(tiers, {'1': 'C', '2': 'S', '3': 'B', '4': 'A', '5': None})
        self.assertEqual((locks, verdicts), old[3:])
        self.assertIn('対戦相手補正', html)
        self.assertNotIn('対戦相手補正', old[2])
        section = html.split('主力</h4>')[1].split('<h4')[0]
        self.assertIn('[2] ポッドデスペア', section)
        self.assertNotIn('[1] クレバス', section)
        self.assertEqual(nar_bridge.ABILITY_WEIGHTS['rel'], .3)
        data = {u: {'score_5': v} for u, v in scores.items()}
        kb.apply_ability_allocation(data)
        self.assertEqual(data['2']['ability_parts']['相対'], 19.5)

    def test_ties_use_old_group_then_numeric_number(self):
        tiers = {'10': 'B', '2': 'B', '3': 'S', '4': 'A', '1': None}
        result, info = opponents._assign(tiers, {'10': 3., '2': 3., '3': 2., '4': 2.}, {})
        self.assertEqual(result, {'10': 'A', '2': 'S', '3': 'B', '4': 'B', '1': None})
        self.assertEqual(info['3']['rank'], 3)
        self.assertNotIn('1', info)
        self.assertEqual(tiers['2'], 'B')
        self.assertEqual(opponents._assign(tiers, {'2': 1.}, {}), (tiers, {}))

    def test_exchange_legacy_opt_out_and_missing_date_bypass(self):
        normal = {'1': {'name': '中央転入馬'}, '2': {'name': '地方馬'}}
        mixed = dict(normal, **{'1': {'name': '[J]中央馬'}})
        tiers = {'1': 'A', '2': 'C'}
        with patch.object(opponents, 'rerank') as call:
            for field, day, env in [
                (mixed, self.day, {}), (normal, None, {}),
                (normal, self.day, {'NANKAN_RELATIVE_OPPONENTS': '0'}),
                (normal, self.day, {'NANKAN_ALLOCATION': 'legacy'}),
                (normal, self.day, {'NANKAN_CSV': '0'}),
            ]:
                with self.subTest(env=env), patch.dict(os.environ, env):
                    self.assertEqual(kb._opponent_tiers(field, tiers, day, '川崎', 1400), (tiers, {}))
            call.assert_not_called()

    def test_broken_snapshot_and_stale_or_missing_month_fall_back(self):
        tiers = {'1': 'A', '2': 'C'}
        with patch.object(opponents, '_load', side_effect=OSError), \
             patch.object(opponents.nar_history, '_scan', return_value=()):
            self.assertEqual(opponents.rerank({}, tiers, self.day, '川崎', 1400), (tiers, {}))
        model = opponents.Rolling()
        model.skill['X'] = (0., opponents.END.toordinal())
        with patch.object(opponents, '_load', return_value=model), \
             patch.object(opponents, '_cards', return_value=[]):
            self.assertEqual(opponents._history(date(2027, 1, 9), ()), (None, {}))
            model.skill['X'] = (0., date(2027, 2, 1).toordinal())
            self.assertEqual(opponents._history(date(2027, 2, 2), ()), (None, {}))

    def test_monthly_and_daily_do_not_duplicate_or_include_race_day(self):
        races, horses = [], []
        for day in ('20261231', '20270101', '20270102'):
            r = [''] * 29
            r[:3] = ['川崎', day, '1']
            r[23] = '1400'
            races.append(r)
            for i in (1, 2):
                h = r[:3] + [''] * 30
                h[5] = h[31] = str(i)
                h[6], h[32] = '馬'+str(i), str(1320+i)
                horses.append(h)
        src = dict(racelist=races, horselist=horses)
        with patch.object(opponents, '_rows', side_effect=lambda rows: rows):
            cards = list(opponents._cards(self.day, date(2027, 1, 2),
                                          {'202701': src, 'daily:20270101': src}))
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0][0], self.day.toordinal())
        self.assertEqual(len(cards[0][1][-1]), 2)


if __name__ == '__main__':
    unittest.main()
