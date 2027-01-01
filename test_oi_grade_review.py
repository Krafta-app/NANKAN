import unittest
from unittest.mock import patch
import keiba_bot as kb
from oi_grade_review import review, workout


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.h = {str(i):dict(name=f'馬{i}',hist=[],power='P:3') for i in range(1,9)}
        self.s = {u:dict(score_ability=30,score_4=0,common_speed_rank=int(u)) for u in self.h}
        self.s['1'].update(score_ability=40)
        self.s['4'].update(score_ability=42,score_4=20,score_chokyo_top=4,score_chokyo_best=2)
        self.s['3'].update(score_ability=50,score_4=2)
        self.names = {u:h['name'] for u,h in self.h.items()}
        self.g = {'馬'+str(i):g for i,g in enumerate('CBCAADDE',1)}

    def run_review(self):
        pts={u:kb._deterministic_total(sc) for u,sc in self.s.items()}
        return review(self.g,self.h,self.s,self.names,pts)

    def test_two_changes_without_forcing_a(self):
        self.assertEqual(workout(self.s['4']),26)
        actual=self.run_review()
        self.assertEqual(actual['馬4'],'B')
        self.assertEqual(actual['馬1'],'B')
        self.assertIn('no_anchor',self.s['1'])
        self.assertEqual(self.g['馬1'],'C')
        self.assertEqual([actual[k] for k in self.names.values()][5:],list('DDE'))

    def test_workout_excluded_points_and_speed_limit(self):
        self.s['4']['score_ability']=49
        self.assertEqual(self.run_review()['馬4'],'B')
        self.s['4']['score_ability']=50
        self.s['5']['common_speed_rank']=1
        self.assertEqual(self.run_review()['馬4'],'A')
        self.assertEqual(self.run_review()['馬5'],'A')
        self.s['4']['common_speed_rank']=5
        self.assertEqual(self.run_review()['馬4'],'A')
        for speed in (6,None):
            self.s['4']['common_speed_rank']=speed
            self.assertEqual(self.run_review()['馬4'],'B')

    def test_locks_and_scratches(self):
        self.h['3']['scratched']=True
        self.s['3']['common_speed_rank']=1
        self.s['1']['grade_reasons']=['直接対決']
        actual=self.run_review()
        self.assertEqual(actual['馬1'],'C')
        self.assertEqual(actual['馬4'],'B')
        self.assertEqual(actual['馬3'], 'C')
        self.assertNotIn('boundary_note', self.s['3'])
        self.s['3']['score_ability']=85
        self.h['3']['scratched']=False
        active=self.run_review()
        self.assertEqual(active['馬3'], 'B')
        self.assertEqual(active['馬4'], 'B')
        self.s['4']['score_ability']=50
        self.assertEqual(self.run_review()['馬4'], 'A')

    def test_local_switch_and_scope(self):
        def run(place='大井',title='一般',flag=None):
            return kb.finalize_grades(self.g,self.h,self.s,[],place,title,oi_a_review=flag)
        with patch.dict('os.environ'):
            import os
            os.environ.pop('NANKAN_OI_A_REVIEW', None)
            self.assertEqual(run(), run(flag=True))
        with patch.dict('os.environ',{'NANKAN_OI_A_REVIEW':'0'}):
            self.assertEqual(run(),run(flag=False))
            self.assertNotEqual(run(),run(flag=True))
            for p,t in [('川崎','一般'),('大井','２歳新馬')]:
                self.assertEqual(run(p,t,False),run(p,t,True))
            self.h['4']['trainer_affiliation']='栗東'
            self.assertEqual(run(flag=False),run(flag=True))
