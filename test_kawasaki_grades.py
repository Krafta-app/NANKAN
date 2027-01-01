import unittest

import kawasaki_grades as kawasaki
import keiba_bot as kb


class KawasakiGradesTest(unittest.TestCase):
    def setUp(self):
        self.horses = {str(i): dict(name=f'試験{i}', jockey=f'騎手{i}', hist=[],
                                    tactic_rank=5, tactic_place=.2, tactic_merit=0)
                       for i in range(1, 11)}
        self.names = {u: h['name'] for u, h in self.horses.items()}
        self.grades = {self.names[u]: 'C' for u in self.names}
        self.grades['試験10'] = 'B'
        self.scores = {u: dict(score_ability=40, race_distance=1400, common_speed_rank=5,
                               jockey_p_base=5) for u in self.horses}
        self.scores['10']['score_ability'] = 52
        self.totals = {u: kb._deterministic_total(s) for u, s in self.scores.items()}

    def decide(self, locks=None):
        return kawasaki.apply(self.grades, self.horses, self.scores, self.names, self.totals, locks)

    def test_1400_limits(self):
        for u in ('5', '6'):
            self.horses[u].update(tactic_rank=4, hist=[dict(rank=5, dist='1600', pas='3-3-4')])
        self.horses['10']['tactic_rank'] = 7
        result = self.decide()
        self.assertEqual([result[self.names[i]] for i in ('5','6','10')], ['B','C','C'])
        self.horses['10']['hist'] = [dict(rank=3, dist=1500, place='川崎')]
        self.scores['5']['race_distance'] = 1500
        self.assertEqual(self.decide(), self.grades)
        self.horses['10'].update(tactic_rank=99, hist=[])
        self.assertEqual(self.decide(), self.grades)

    def test_missing_predictions_and_speed(self):
        self.horses['1']['review_d'] = (1400, [], 0, .43)
        self.horses['10']['review_d'] = (1400, [], 0, .20)
        result = self.decide()
        self.assertEqual([result['試験1'], result['試験10']], ['B','C'])
        self.scores['10']['common_speed_rank'] = 3
        self.horses['1']['tactic_place'] = None
        self.assertEqual(self.decide(), self.grades)
        self.horses['10'].update(tactic_place=None, review_d=(1400, [], 0, 0))
        self.scores['10']['common_speed_rank'] = 9
        self.assertEqual(self.decide(), self.grades)

    def test_protect_prior_reviews_and_exclude_scratches(self):
        self.horses['1']['review_d'] = (1400, [], 0, .75)
        for note in ('直接対決','前走騎手が他馬に騎乗'):
            self.scores['1']['grade_reasons'] = [note]
            self.assertEqual(self.decide(), self.grades)
        self.scores['1']['grade_reasons'] = []
        self.assertEqual(self.decide([dict(winner='試験2', loser='試験1', strength='clear')]), self.grades)
        self.horses['1']['scratched'] = True
        self.assertEqual(self.decide(), self.grades)

    def test_only_ordinary_kawasaki_and_no_second_bonus(self):
        self.horses['1']['review_d'] = (1400, [], 0, .72)
        def call(place='川崎', title='一般'):
            return kb.finalize_grades(self.grades, self.horses, self.scores, [], place, title)
        for place in ('浦和','船橋','大井'):
            self.assertEqual(call(place)['試験1'], 'C')
        call(title='2歳新馬')
        self.assertFalse(self.scores['1'].get('kawasaki_note'))
        result = call()
        self.assertEqual(result['試験1'], 'B')
        self.assertEqual(call(), result)
        text = kb.build_evaluation_list(result, self.horses, self.scores, '川崎')
        self.assertEqual(text.count('[1] 川崎判定 C→B'), 1)
        self.assertEqual({u:kb._deterministic_total(s) for u,s in self.scores.items()},self.totals)
        self.assertNotIn('最高点', text)
        self.horses['1']['trainer_affiliation'] = '栗東'
        call()
        self.assertFalse(self.scores['1'].get('kawasaki_note'))
