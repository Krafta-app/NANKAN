import unittest
from unittest.mock import patch
import keiba_bot as kb
import oi_policy as oi


def run(rank, pos, gate=1):
    return dict(rank=rank, pas=f'{pos}-4', gate_no=gate, field_size=12, dist=1200,
                jockey='甲', place='大井')


class OiTest(unittest.TestCase):
    def setUp(self):
        self.fail = [run(9, 6), run(8, 5)]
        self.lead = [run(1, 1), run(3, 1)] + self.fail
        self.wide = [run(2, 3, 10)] + self.fail
        self.horses = {str(i):dict(hist=list(self.fail), name=f'馬{i}',power='P:4',jockey='甲')
                       for i in range(1,13)}
        self.proj = {str(i):dict(lead=-j, notes=[], stalk=False, recovery=False)
                     for j,i in enumerate([1,10,11,2,3,4,5,6,7,8,9,12])}

    def test_need_and_unknown(self):
        for runs in (self.lead+[run(3,6)], self.wide[:2], self.wide+[run(2,0)],
                     self.wide+[run(3,2,0)], self.fail):
            self.assertIsNone(oi.dependence(runs))
        self.assertEqual(oi.dependence(self.wide)[0],'外枠先行')
        self.assertEqual(oi.dependence(self.lead)[0],'逃げ')

    def test_clear_hana_and_close(self):
        self.horses['1']['hist']=self.lead
        self.horses['10']['hist']=self.lead
        self.horses['12']['hist']=self.lead
        changes=oi.adjust(self.horses,self.proj)
        self.assertEqual([changes[u][0] for u in ('1','10','12')],[2,0,-2])
        self.proj['10']['lead']=-.2
        self.assertEqual(oi.adjust(self.horses,self.proj)['1'][0],0)
        self.assertFalse(oi.adjust(self.horses,{}))

    def test_gate_and_either(self):
        for u in ['1','2','10','12']:
            self.horses[u]['hist']=self.wide
        self.horses['11']['hist']=self.wide+[run(1,1)]
        changes=oi.adjust(self.horses,self.proj)
        self.assertEqual([changes[u][0] for u in ('1','2','10','11','12')],[0,-2,2,2,-2])
        self.horses['10']['uma_id']='manual'
        self.assertNotIn('10', oi.adjust(self.horses,self.proj,{'manual':{'番手':'◯'}}))

    def test_race_scope(self):
        self.horses['10']['hist']=self.wide
        with patch.object(kb.corner_model,'project',return_value=self.proj), patch.dict('os.environ',NANKAN_OI_REFINEMENT='1'):
            for place in ['大井','川崎']:
                text,_,bonus=kb.predict_pace_python(self.horses,{},place+' ダ1,200m（外）')
                self.assertEqual('◆好走条件' in text,place=='大井')
                if place=='大井':
                    self.assertEqual(bonus['10'],2)

    def test_transfer(self):
        for runs, place, rank, expected in [(0,'JRA',1,6.5),(0,'京都',9,1.4),
                                             (1,'JRA',2,0),(0,'大井',2,0),(0,'JRA',None,0)]:
            sc = dict(ability_runs=runs)
            kb.apply_oi_transfer(sc,[dict(text="能試"), dict(place=place,rank=rank)])
            kb.apply_ability_allocation({'1':sc})
            self.assertEqual(sc['ability_parts']['前走'],expected)

    def test_e_guards(self):
        scores = {u:dict(score_ability=60 if u=='1' else 18, score_2=3,
                         has_no_relative=False, e_recent_starts=[[8,6]]*3,common_speed_rank=9) for u in self.horses}
        scores['2']['common_speed_rank']=None
        scores['3']['score_2']=10
        scores['4']['e_recent_starts']=[[8,0]]*3
        scores['5']['has_no_relative']=True
        scores['6']['score_pace']=2
        scores['7']['score_ability']=21
        grades = kb._rank_from_totals([(self.horses[u]['name'],kb._deterministic_total(sc)) for u,sc in scores.items()])
        for place, enabled in [('浦和',True),('大井',False),('大井',True)]:
            result = kb.finalize_grades(grades,self.horses,scores,[],place,oi_extension=enabled)
            self.assertEqual([u for u in result if result[u]=='E'],
                             [f'馬{i}' for i in range(8,13)] if enabled and place=='大井' else [])


if __name__ == '__main__':
    unittest.main()
