import unittest
from datetime import date,timedelta
from types import SimpleNamespace
from unittest.mock import patch
import nankan_tactics as nt
import keiba_bot as kb
import nar_history as nh

class SelectionTest(unittest.TestCase):
    def test_protection(self):
        for g in 'SE':
            self.assertEqual(nt.decision(g,g,20,6,1,2,.3,False)[0],g)
        for lock in [True,False]:
            self.assertEqual(nt.decision('C','D',40,1,2,1,.35,lock)[0],'C')
        self.assertEqual(nt.decision('D','D',32,1,2,1,.36,True)[0],'D')
        self.assertEqual(nt.decision('D','D',20,6,5,0,.16,False)[0],'C')
        self.assertEqual(nt.decision('D','D',20,6,5,0,.1599,False)[0],'D')
        self.assertEqual(nt.decision('A','A',64,2,1,1,.65,False)[0],'B')
        self.assertEqual(nt.decision('A','A',64,1,1,1,.65,False)[0],'A')

        self.assertEqual(nt.decision('A','A',65,2,1,1,.65,False)[0],'A')
        self.assertEqual(nt.decision('C','C',35,2,3,1,.3,False)[0],'B')
        self.assertEqual(nt.decision('C','C',34,2,3,1,.3,False)[0],'C')

    def test_pre_race_only_and_missing_history(self):
        today=date(2026,12,30)
        field={str(i):dict(name='馬'+str(i),jockey='甲',hist=[dict(pas=str(i),rank=i,place='大井',dist=1400,field_size=9)]*3) for i in range(1,10)}
        races={};runs=[]
        for k in [-1,0,1,2,3]:
            day=today-timedelta(days=k)
            e=nh.RaceRow('大井',day,1,dist=1400,field_size=9,first_three=35,corner_positions={i:[i] for i in range(1,10)})
            races[e.key]=e
            for u,h in field.items():
                runs.append(SimpleNamespace(race_key=e.key,day=day,place='大井',rno=1,umaban=int(u),horse=h['name'],jockey='甲',dist=1400,rank=int(u)))
        history=nh.NarHistory(races,runs)
        x=nt.card(history,today,'大井',1400,'Ｃ１',field,list(field),'M',{},False)
        self.assertEqual([a[0] for a in x['h']['1']['prior']],[today.toordinal()-i for i in (1,2,3)])
        self.assertFalse(nt.forecast(None,today,'大井',1400,'Ｃ１',field,list(field),'M',{},False))
        with patch.object(kb.nar_bridge,'history',return_value=history),patch.dict('os.environ',NANKAN_TACTICS='1'):
            t=kb.predict_pace_python(field,{},'大井 ダ1400m',race_title='Ｃ１',race_day=today)[0]
            self.assertIn('同距離の標準',t)
            self.assertIn('tactic_rank',field['1'])
            kb.predict_pace_python(field,{},'大井 ダ1400m',race_title='新馬戦',race_day=today)
            self.assertNotIn('tactic_rank',field['1'])

    def test_changed_leader(self):
        x=dict(order=['5','3','9'],localpace='H')
        m=dict(pace=.1,h={'5':[.1],'3':[.30],'9':[.25]})
        self.assertEqual(nt.front(x,[{}]*6,m),(['3','5','9'],'M'))
