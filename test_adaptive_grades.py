import unittest
from unittest.mock import patch

import grade_policy as gp
import keiba_bot as kb


class AdaptiveGrades(unittest.TestCase):
    def setUp(self):
        self.horses = {str(i): dict(name=f'馬{i}', hist=[], power='P:3', jockey='甲')
                       for i in range(1, 11)}
        self.scores = {u: dict(score_ability=40-int(u), common_speed_rank=int(u),
                               jockey_p_base=3, ability_last_rank=7, days_since_start=20)
                       for u in self.horses}
        self.grades = {h['name']: 'A' if u == '1' else 'B' for u,h in self.horses.items()}
        self.first = self.scores['1']
        self.first.update(score_ability=60, jockey_p_base=8, ability_last_rank=2)
        self.last = self.scores['10']
        self.last.update(score_ability=18, e_recent_starts=[(7, 5), (4, 4), (8, 8)])
        self.grades['馬10'] = 'D'

    def grade(self, adaptive=True):
        return kb.finalize_grades(self.grades, self.horses, self.scores, [], '船橋',
                                  specialized=True, adaptive=adaptive)

    def test_strong_candidate_and_recalculation(self):
        self.first['score_ability'] = 64
        self.assertEqual(self.grade()['馬1'], 'A')
        self.first['score_ability'] = 65
        self.assertEqual(self.grade(False)['馬1'], 'A')
        self.assertEqual(self.grade()['馬1'], 'S')
        self.first['days_since_start'] = 90
        self.assertEqual(self.grade()['馬1'], 'A')
        self.grades['馬1'] = 'S'
        self.assertEqual(self.grade()['馬1'], 'A')
        self.first['score_4'] = 10
        self.assertEqual(self.grade()['馬1'], 'S')

    def test_reliance_on_lead(self):
        self.first.update(score_pace=5, e_recent_starts=[(2, 1), (8, 2), (2, 1)])
        self.assertEqual(self.grade()['馬1'], 'A')
        self.first['e_recent_starts'][1] = (2, 2)
        self.assertEqual(self.grade()['馬1'], 'S')

    def test_a_threshold_independent_of_other_scores(self):
        # 同点・僅差・離れた組み合わせでも、この馬の条件だけで判定する。
        for second, third in [(60, 60), (59, 58), (85, 70), (40, 35)]:
            with self.subTest(second=second, third=third):
                self.scores['2']['score_ability'] = second
                self.scores['3']['score_ability'] = third
                self.assertEqual(self.grade()['馬1'], 'A')
                self.assertNotIn('no_anchor', self.first)
        self.first['score_ability'] = 59
        self.assertEqual(self.grade()['馬1'], 'B')
        self.assertIn('S・A該当なし', self.first['no_anchor'])
        self.first['score_ability'] = 60
        self.assertEqual(self.grade()['馬1'], 'A')
        self.assertNotIn('no_anchor', self.first)

    def test_no_forced_axis_after_locks(self):
        with patch.object(kb, 'apply_internal_rank_locks', return_value={**self.grades, '馬1':'B'}):
            self.assertEqual(self.grade(False)['馬1'], 'B')
            self.assertEqual(self.grade()['馬1'], 'B')
            self.assertIn('S・A該当なし', self.first['no_anchor'])

    def test_lower_boundary(self):
        self.assertEqual(self.grade(False)['馬10'], 'D')
        self.assertEqual(self.grade()['馬10'], 'E')
        for changes in [dict(score_2=10), dict(score_5=40), dict(ability_last_rank=4),
                        dict(e_recent_starts=[(7,1), (6,3), (8,5)])]:
            with patch.dict(self.last, changes):
                self.assertEqual(self.grade()['馬10'], 'D')
        for changes in [dict(common_speed_rank=None), dict(e_recent_starts=[(7,2)]),
                        dict(e_recent_starts=[(7,2), (6,3), (8,0)])]:
            self.assertFalse(gp.low_candidate({**self.last, **changes},18,10,3))
        self.last.update(common_speed_rank=2, score_pace=1)
        self.assertEqual(self.grade()['馬10'], 'C')
