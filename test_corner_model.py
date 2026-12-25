import re
import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

import corner_model as cm
import keiba_bot as kb
from scripts.evaluate_corner import targets


def field():
    rows = {}
    for u, positions in enumerate(([4, 5, 5], [9, 8, 9], [6, 6, 7], [7, 9, 8],
                                  [1, 1, 1], [2, 3, 3], [3, 2, 2], [9, 9, 9], [5, 4, 6]), 1):
        runs = [dict(pas=str(p), rank=p, jockey='甲', dist=1400, place='浦和',
                     gate_no=u, field_size=9) for p in positions]
        rows[str(u)] = dict(name=f'馬{u}', jockey='甲', hist=runs)
    return rows


class CornerTest(unittest.TestCase):
    def test_field_and_scratches(self):
        horses = field()
        f = cm.features(horses, 1400, '浦和')
        self.assertTrue(f['1']['rail'])
        self.assertEqual(f['6']['inside_press'], f['5']['press'])
        self.assertEqual(f['7']['two_in_press'], f['5']['press'])
        self.assertGreater(f['7']['follow'], 0)
        self.assertGreater(f['7']['space'], 0)
        horses['6']['scratched'] = True
        f = cm.features(horses, 1400, '浦和')
        self.assertNotIn('6', f)
        self.assertEqual(f['7']['inside_press'], f['5']['press'])

    def test_intent_and_neighbour(self):
        horses = field()
        standard = cm.project(horses, {}, {}, 1400, '浦和')
        specific = cm.project(horses, {'5': '控えて運ぶ', '8': '出遅れが多い'}, {}, 1400, '浦和')
        self.assertEqual(next(iter(standard)), '5')
        self.assertLess(specific['5']['lead'], standard['5']['lead'])
        self.assertGreater(specific['7']['five'], standard['7']['five'])
        self.assertTrue(standard['6']['stalk'])
        self.assertTrue(any('内の5番' in x for x in standard['7']['notes']))
        self.assertEqual(cm._start_issue('前走は出遅れてしまった'), 'once')
        self.assertEqual(cm._start_issue('発馬が決まれば'), '')

    def test_recovery_and_dependency(self):
        horses = field()
        horses['5']['hist'][0].update(pas='8', rank=7)
        r = cm.project(horses, {'5': 'ゲートでアオり気味だった'}, {}, 1400, '浦和')
        self.assertTrue(r['5']['recovery'])
        horses['5']['hist'].append(dict(pas='3', rank=7))
        self.assertTrue(cm.features(horses, 1400, '浦和')['5']['need'])
        horses['5']['hist'][-1]['rank'] = 2
        self.assertFalse(cm.features(horses, 1400, '浦和')['5']['need'])

    def test_no_current_outcome(self):
        horses = field()
        first = cm.project(horses, {}, {}, 1400, '大井')
        horses['7'].update(pop=1, rank=1, pas='1-1')
        self.assertEqual(first, cm.project(dict(reversed(list(horses.items()))), {}, {}, 1400, '大井'))
        horses['7']['early_rider_rates'] = (.12, .2)
        self.assertNotEqual(first['7']['lead'], cm.project(horses, {}, {}, 1400, '大井')['7']['lead'])

    def test_times_join_only_past(self):
        day = date(2026, 12, 21)
        x = SimpleNamespace(day=date(2026, 12, 1), place='浦和', dist=1400,
                            race_key='a', time_sec=90, agari=39)
        def prior(name, before):
            self.assertEqual(before, day)
            return [x]
        hist = SimpleNamespace(horse_runs=prior, races={'a': SimpleNamespace(opening=12.1)})
        horse = field()['1']
        for run, dt in zip(horse['hist'], ['26.12.1', '26.12.21', '不明']):
            run['date'] = dt
        cm.attach_past_times({'1': horse}, day, hist)
        self.assertEqual(horse['hist'][0]['opening'], 12.1)
        self.assertNotIn('opening', horse['hist'][1])
        self.assertNotIn('opening', horse['hist'][2])
        self.assertEqual(cm.splits(horse['hist'][0], 1400)[1],
                         cm.splits(dict(place='浦和', time=90, text='(3F 39.0)'), 1400)[1])

    def test_five_slots_and_rendering(self):
        horses = field()
        horses['9']['hist'] = []
        with patch.object(kb, 'fetch_past_race_1f_times', return_value=None):
            text, _, _ = kb.predict_pace_python(horses, {}, '浦和1400m')
        five = re.findall('[①-⑳]', text.split('◆前5頭（想定順） ')[1].splitlines()[0])
        self.assertEqual(len(set(five)), 5)
        self.assertNotIn('⑨', five)
        self.assertIn('ハナ候補は⑤', text)
        self.assertIn('逃げ実績加点：⑤', text)
        self.assertIn('◆隊列図（内から外） 5 ', text)
        lines = text.split('◆最初のコーナーまでの位置取り')[1].split('\n◆')[0]
        self.assertEqual(five, re.findall('^([①-⑳])', lines, re.M)[:5])

    def test_ties(self):
        y = targets(dict(a=1, b=1, c=3, d=4, e=5, f=5))
        self.assertEqual(y['b'][0], 1)
        self.assertEqual(y['e'][1], .5)
        self.assertEqual(sum(v[1] for v in y.values()), 5)

    def test_fallback(self):
        self.assertFalse(cm.project(field(), {}, {}, 1400, '船橋'))
        self.assertFalse(cm.project({'1': field()['1']}, {}, {}, 1400, '浦和'))
