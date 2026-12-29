import unittest
from unittest.mock import patch
import keiba_bot as kb
import oi_tempo
from oi_grade_review import review_positions


class OiWeekTest(unittest.TestCase):
    def setUp(self):
        self.h = {str(i): dict(name=f'馬{i}', oi_front_rank=i, hist=[
            dict(place='大井', dist=1400, pas=f'{i}-{i}', field_size=7, rank=5)
        ]) for i in range(1,8)}
        self.names = {u:h['name'] for u,h in self.h.items()}
        self.pts = dict(zip(self.h, (70, 43, 35, 65, 30, 35, 10)))
        self.s = {u:dict(common_speed_rank=int(u),jockey_p_base=6) for u in self.h}
        self.g = dict(zip(self.names.values(), 'SCCADDE'))

    def review(self, previous=None):
        grades = review_positions(self.g,previous or self.g,self.h,self.s,self.names,self.pts)
        return ''.join(grades.values())

    def test_boundaries(self):
        self.assertEqual(self.review(), 'SBBBCCE')
        self.assertEqual(''.join(self.g.values()), 'SCCADDE')

    def test_prior_decisions(self):
        self.s['2']['grade_reasons'] = ['直接対決']
        self.s['3']['grade_reasons'] = ['前走騎手が他馬に騎乗']
        self.h['6']['scratched'] = True
        self.assertEqual(self.review(dict(self.g, 馬5='C')), 'SCCBDDE')

    def test_missing_ranks_and_gap(self):
        self.h['3'].pop('oi_front_rank')
        self.s['2'].pop('common_speed_rank')
        self.pts['4'] = 66
        self.pts['5'] = 29
        self.s['6']['jockey_p_base'] = None
        self.assertEqual(self.review(), 'SCCADDE')

    def test_pace_scope(self):
        x = oi_tempo.features(self.h,1200,'Ｃ１')
        self.assertEqual(x['C1'],1)
        self.assertEqual(x['短縮'],1)
        self.assertTrue(oi_tempo.predict(self.h,1200,'Ｃ１'))
        self.assertIsNone(oi_tempo.predict(self.h,1650,'Ｃ１'))
        for u in ['1','2','3']:
            self.h[u]['hist'] = []
        self.assertIsNone(oi_tempo.predict(self.h,1200,'Ｃ１'))

    def test_skip_debut_and_clear_positions(self):
        with patch.object(oi_tempo,'predict') as forecast:
            kb.predict_pace_python(self.h,{},'大井 ダ1200m',race_title='新馬戦')
            forecast.assert_not_called()
            self.assertTrue(all('oi_front_rank' not in h for h in self.h.values()))

    def test_scope_and_switch(self):
        with patch.object(oi_tempo,'predict',return_value=('スローペース','テスト')) as forecast, \
                patch.dict('os.environ', NANKAN_OI_WEEK='1', NANKAN_OI_REFINEMENT='1'):
            def call(course='大井'):
                return kb.predict_pace_python(self.h,{},course+' ダ1,200m',race_title='Ｃ１')[0]
            call('浦和')
            self.h['1']['trainer_affiliation']='JRA'
            call()
            self.h['1']['trainer_affiliation']='大井'
            with patch.dict('os.environ', NANKAN_OI_WEEK='0'):
                call()
            forecast.assert_not_called()
            self.assertIn('ペース予想：S：テスト',call())
            forecast.assert_called_once_with(self.h,1200,'Ｃ１')
