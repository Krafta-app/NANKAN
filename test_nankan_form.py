from datetime import date
import unittest
import nankan_form as nf
import nar_history as nh


class FormTest(unittest.TestCase):
    def setUp(self):
        self.h={str(i):dict(name='馬'+str(i), tactic_place=.01, tactic_rank=9,
            review_d=(1400,[[1,7,12,10]],0,.01),form_estimate=.01,
            hist=[dict(field_size=12,pop=11,rank=10)]*4) for i in range(1,13)}
        self.names={k:h['name'] for k,h in self.h.items()}
        self.g={v:'C' for v in self.names.values()}
        self.s={k:dict(jockey_p_base=1,common_speed_rank=11,days_since_start=20) for k in self.h}
        self.pts={k:40 for k in self.h}
        self.pts['1']=5

    def calc(self,locks=None):
        return nf.adjust(self.g,self.h,self.s,self.names,self.pts,locks or [])

    def strong(self,k):
        self.h[k].update(form_estimate=.9,tactic_place=.7,review_d=(1400,[[1,1]],0,.8),
                         hist=[dict(field_size=10,pop=1,rank=1)]*3)
        self.s[k].update(jockey_p_base=10,common_speed_rank=1)
        self.pts[k]=75

    def test_confirmation_and_demotion(self):
        self.g.update(馬1='S',馬2='A',馬3='A',馬4='S',馬5='B')
        self.strong('2');self.strong('3')
        self.h['4'].pop('form_estimate')
        self.s['3']['grade_reasons']=['直接対決']
        result=self.calc()
        self.assertEqual([result['馬'+str(i)] for i in range(1,6)],list('ASAAB'))
        self.assertIn('不足',self.s['4']['boundary_note'])
        self.assertEqual(result,self.calc())

    def test_e_needs_confirmation(self):
        self.assertEqual(self.calc()['馬1'],'E')
        self.h['1']['review_d'][1][0][1]=1
        self.assertNotEqual(self.calc()['馬1'],'E')
        self.s['1']['common_speed_rank']=2
        self.assertEqual(self.calc()['馬1'],'C')
        self.g['馬1']='E';self.strong('1')
        self.assertEqual(self.calc()['馬1'],'D')
        self.g['馬1']='D'
        self.assertEqual(self.calc()['馬1'],'C')

    def test_protected(self):
        self.h['1']['scratched']=True
        self.s['2']['kawasaki_note']='川崎判定'
        self.h['3']['tactic_place']=None
        self.assertEqual([self.calc()['馬'+str(i)] for i in (1,2,3)],list('CCC'))
        self.h['1']['scratched']=False
        result=self.calc([dict(winner='馬1',loser='馬2')])
        self.assertEqual(result['馬1'],'C')
        self.g['馬1']=self.g['馬2']='S'
        self.s['2'].pop('kawasaki_note')
        self.strong('2')
        result=self.calc([dict(winner='馬1',loser='馬2')])
        self.assertEqual((result['馬1'],result['馬2']),('A','A'))

    def test_time_and_model(self):
        self.assertEqual(nf._past([(1,), (2,), (366,), (367,), (368,)],367,8),[(2,),(366,)])
        self.assertFalse(nf.predict(None,date(2027,1,2),'川崎',1400,self.h))
        def history(days):
            runs=[];races={}
            for day in days:
                e=nh.RaceRow('川崎',day,1,dist=1400,field_size=12,corner_positions={})
                races[e.key]=e
                for k,h in self.h.items():
                    runs.append(nh.RunRow('川崎',day,1,int(k),1,h['name'],'牡',3,'甲','乙','',55,460,0,int(k),89+int(k)/10,39,int(k),1400,12))
            return nh.NarHistory(races,runs)
        day=date(2027,1,2);yesterday=date(2027,1,1)
        a=nf.predict(history([yesterday]),day,'川崎',1400,self.h)
        b=nf.predict(history([yesterday,day,date(2027,1,3)]),day,'川崎',1400,self.h)
        self.assertEqual(a,b)
        self.assertEqual(len(a),12)
        self.assertTrue(all(0<p<1 for p in a.values()))
