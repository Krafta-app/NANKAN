import unittest
from unittest.mock import patch

import grade_policy as gp
import keiba_bot as kb


class GradeBoundaries(unittest.TestCase):
    def setUp(self):
        self.horses = {str(i): dict(name=f'馬{i}', hist=[], power='P:4', jockey='甲')
                       for i in range(1, 11)}
        self.scores = {u: dict(score_ability=35-int(u), score_4=5,
                               jockey_p_base=5, common_speed_rank=int(u))
                       for u in self.horses}
        self.first = self.scores['1']
        self.first.update(score_ability=65, score_4=10, jockey_p_base=8,
                          ability_last_rank=1, common_speed_rank=2)

    def grade(self, title='一般', enabled=True):
        vals = [(h['name'],kb._deterministic_total(self.scores[u])) for u,h in self.horses.items()]
        bands = kb._rank_from_totals(vals)
        return kb.finalize_grades(bands, self.horses, self.scores, [], '大井',
                                  title, specialized=enabled)

    def text(self, grades):
        return kb.build_evaluation_list(grades, self.horses, self.scores, '大井', 1400)

    def test_ordinary(self):
        grades = self.grade()
        self.assertEqual(grades['馬1'], 'S')
        self.assertIn('速度2位', self.text(grades))
        for key,value in [('common_speed_rank',3), ('jockey_p_base',7),
                          ('ability_last_rank',4), ('ability_last_rank',None)]:
            with patch.dict(self.first,{key:value}):
                self.assertEqual(self.grade()['馬1'],'A')
        self.assertEqual(gp.ordinary('S',self.first,69,10)[0],'A')
        self.assertEqual(gp.ordinary('S',self.first,70,7)[0],'A')
        self.assertEqual(gp.ordinary('S',self.first,70,8)[0],'S')
        self.assertEqual(gp.ordinary('B',self.first,50,10)[0],'B')
        self.assertEqual(gp.ordinary('E',self.first,15,10)[0],'E')

    def test_two_s_candidates_remain_on_their_own_merits(self):
        self.scores['2'].update(score_ability=65, score_4=5, jockey_p_base=8,
                                ability_last_rank=3, common_speed_rank=1)
        for bonus in (5, 10, 15):
            with patch.dict(self.scores['2'], score_4=bonus):
                grades = self.grade()
                self.assertEqual([grades['馬1'], grades['馬2']], ['S', 'S'])
                self.assertIn('S〜B評価　計2頭（S2・A0・B0）', self.text(grades))

    def test_debut_requires_support(self):
        self.assertEqual(self.grade('２歳新馬')['馬1'],'A')
        self.horses['1']['hist']=[dict(text='初出走時勝率騎手 ２０.０調教師 ２１.０')]
        self.assertEqual(self.grade('２歳新馬')['馬1'],'A')
        self.first['score_chokyo_top']=2
        result=self.grade('２歳新馬')
        self.assertEqual(result['馬1'],'S')
        self.assertIn('調教師21%',self.text(result))
        self.assertEqual(self.grade('２歳新馬'),result)
        self.assertEqual(self.first['grade_kind'],gp.DEBUT)
        self.assertEqual(self.grade('２歳新馬',False)['馬1'],'S')
        self.assertNotIn('grade_kind',self.first)

    def test_debut_low(self):
        h={'hist':[dict(text='初出走時勝率 騎手 4.9 調教師5.0')]}
        for data,expected in [(h,'E'), ({},'D'), ({'hist':[dict(text='初出走時勝率 騎手0調教師0')]},'D')]:
            self.assertEqual(gp.new_horse('D',data,{'score_4':3},19,8)[0],expected)
        self.assertEqual(gp.new_horse('D',h,{'score_4':0},19,8)[0],'D')

        self.assertEqual(gp.new_horse('D',h,{'score_4':3},20,8)[0],'D')
        self.assertEqual(gp.new_horse('D',h,{'score_4':3},19,7)[0],'D')

    def test_exchange_and_transfer(self):
        runs = [dict(rank=i,place='JRA') for i in (1,2,3,2,6)]
        self.horses['1'].update(hist=runs,trainer_affiliation='大井')
        self.grade()
        self.assertEqual(self.first['grade_kind'],gp.ORDINARY)
        self.horses['1']['trainer_affiliation']='栗東'
        for sc in self.scores.values():
            sc['jockey_p_enabled']=False
        self.assertEqual(self.grade()['馬1'],'S')
        self.assertEqual(self.first['grade_kind'],gp.EXCHANGE)
        self.horses['1']['hist']=runs[:3]
        self.assertEqual(self.grade()['馬1'],'A')
        self.horses['1']['hist']=runs
        self.horses['2'].update(hist=runs, trainer_affiliation='美浦')
        self.scores['2'].update(score_ability=64,score_4=11)
        self.assertNotIn('S',self.grade().values())
        self.assertIn('複数',self.first['boundary_note'])

    def test_exchange_e(self):
        for i in range(1,5):
            self.horses[str(i)]['trainer_affiliation']='JRA'
        for sc in self.scores.values():
            sc['jockey_p_enabled']=False
        self.horses['10']['hist']=[dict(rank=i) for i in (4,6,9)]
        self.assertNotIn('E',self.grade().values())
        self.assertEqual(self.grade('交流（ＪｐｎⅡ）')['馬10'],'E')
        self.scores['10']['common_speed_rank']=None
        # 30点はC、29点はD。速度不明のため地方馬のE条件から外れる。
        self.assertEqual(self.grade('交流（ＪｐｎⅡ）')['馬10'],'C')
        self.scores['10']['score_4']=4
        self.assertEqual(self.grade('交流（ＪｐｎⅡ）')['馬10'],'D')
