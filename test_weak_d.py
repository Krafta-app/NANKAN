"""多頭数の通常戦に限ったDからEへの変更条件。"""
import unittest

import nankan_form as nf


class WeakDTest(unittest.TestCase):
    def setUp(self):
        self.horses = {
            str(i): dict(tactic_rank=10, form_estimate=.03, tactic_place=.03,
                         review_d=(1400, [[1, 8, 12, 9]] * 3, 0, .03),
                         hist=[dict(rank=8, pop=10, field_size=12, pas='7-2-2') for _ in range(4)])
            for i in range(1, 13)
        }
        self.scores = {u: dict(days_since_start=17, jockey_p_base=2, common_speed_rank=9)
                       for u in self.horses}
        self.names = {u: '馬' + u for u in self.horses}
        self.points = {u: 24 for u in self.horses}
        self.grades = {name: 'B' for name in self.names.values()}
        self.grades['馬1'] = 'D'

    def calculate(self, locks=()):
        return nf.adjust(self.grades, self.horses, self.scores, self.names, self.points, locks)

    def test_e_does_not_change_points_or_other_grades(self):
        expected = {**self.grades, '馬1': 'E'}
        self.assertEqual(self.calculate(), expected)
        self.assertEqual(self.calculate(), expected)
        self.assertIn('序盤4番手以下', self.scores['1']['boundary_note'])
        self.assertEqual(self.points['1'], 24)

    def test_known_position_and_finish_required(self):
        row = self.horses['1']['hist'][1]
        for pas in ('1-8-9', '3-9', '', '-8-9', '13-4'):
            with self.subTest(pas=pas):
                row['pas'] = pas
                self.assertEqual(self.calculate()['馬1'], 'D')
        row['pas'] = '7-8-9'
        for rank in (None, 0, 1, 4, 13):
            with self.subTest(rank=rank):
                row['rank'] = rank
                self.assertEqual(self.calculate()['馬1'], 'D')

    def test_no_override_when_evidence_is_missing_or_stronger(self):
        for field, value in [('jockey_p_base', 6), ('jockey_p_base', None),
                             ('common_speed_rank', 6), ('common_speed_rank', 0),
                             ('days_since_start', 91), ('score_pace', 2)]:
            with self.subTest(field=field):
                self.scores['1'][field] = value
                self.assertEqual(self.calculate()['馬1'], 'D')
                self.setUp()
        self.horses['1']['tactic_rank'] = 8
        self.assertEqual(self.calculate()['馬1'], 'D')
        self.horses['1']['tactic_rank'] = 10
        self.points['1'] = 31
        self.assertEqual(self.calculate()['馬1'], 'D')
        self.points['1'] = 24
        self.horses['1']['form_estimate'] = .05
        self.assertEqual(self.calculate()['馬1'], 'D')
        self.horses['1']['form_estimate'] = .03
        self.horses['12']['scratched'] = True
        self.assertEqual(self.calculate()['馬1'], 'D')

    def test_protect_prior_winner(self):
        self.grades['馬2'] = 'D'
        self.horses['2']['hist'][0]['pas'] = '1-2'
        self.assertEqual(self.calculate()['馬1'], 'E')
        lock = dict(winner='馬1', loser='馬2', strength='strong')
        self.assertEqual(self.calculate([lock]), self.grades)


if __name__ == '__main__':
    unittest.main()
