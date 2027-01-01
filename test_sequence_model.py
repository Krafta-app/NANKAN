"""序盤の予測は日付・取消・データ不足を含めて再現可能にする。"""
from datetime import date, timedelta
from types import SimpleNamespace
import unittest

import nar_history as nar
import sequence_model as sm


class SequenceTest(unittest.TestCase):
    target=date(2027,1,2)

    def sample(self, future=False):
        races={}; entries=[]
        for ago in range(-1 if future else 1,31):
            day=self.target-timedelta(days=ago)
            e=nar.RaceRow('川崎',day,1,dist=900,field_size=6,opening=17.4,first_three=29.7,
                          corner_positions={i:[i if ago>0 else 7-i,7-i] for i in range(1,7)})
            races[e.key]=e
            for u in range(1,7):
                entries.append(SimpleNamespace(day=day,place=e.place,horse=f'馬{u}',jockey=f'騎{u}',rank=u,
                    race_key=e.key,rno=1,dist=900,umaban=u,waku=u))
        return nar.NarHistory(races,entries)

    def test_no_same_day_or_future(self):
        a,b=sm.history_index(self.sample()),sm.history_index(self.sample(True))
        h={str(i):dict(name=f'馬{i}',jockey=f'騎{i}') for i in range(1,7)}
        def features(index):
            return sm.features(index,self.target.toordinal(),'川崎',900,h)
        values=features(a)
        self.assertEqual(values,features(b))
        self.assertEqual(len(values),6)
        self.assertEqual(values['1'][12],1)
        self.assertEqual(values['6'][12],0)
        self.assertGreater(values['1'][19],values['6'][19])
        self.assertEqual(len(values['1']),161)
        self.assertEqual(len(sm.predict(values)['1']),7)
        h['6']['scratched']=True
        self.assertNotIn('6',features(a))

    def test_draw_and_distance(self):
        a=sm.history_index(self.sample())[1]
        def draw(distance,gate):
            return sm.draw_history(a,'川崎',distance,self.target.toordinal(),gate,6)
        self.assertEqual(draw(900,1)[0],60)
        self.assertGreater(draw(900,1)[1],draw(900,6)[1])
        self.assertEqual(draw(1400,1),[0]*10)
        self.assertEqual([sm.frame(i,12) for i in range(1,13)],[1,2,3,4,5,5,6,6,7,7,8,8])
        self.assertEqual([sm.zone(i,12) for i in (1,4,5,8,9,12)],[0,0,1,1,2,2])

    def test_lead_protection_and_order(self):
        order=list('123456')
        h={u:dict(hist=[{'pas':u+'-1'}]*3) for u in order}
        m=dict(h={u:[.2,.2,.2] for u in order})
        p={u:[.2]*7 for u in order}
        p['3']=[.8]*7
        def rank(place):
            return sm.rerank(place,order,h,m,m,p)
        self.assertEqual(rank('川崎')[0],'1')
        self.assertEqual(rank('浦和'),list('312456'))
        h['1']['hist'][2]={'pas':'4-1'}
        self.assertEqual(rank('川崎')[0],'3')
        del p['4']
        self.assertEqual(sorted(rank('船橋')),order)
        self.assertEqual(rank('船橋')[3],'4')
        h['3']['scratched']=True
        self.assertEqual(rank('川崎'),order)
        self.assertEqual(sm.rerank('川崎',order,h,m,m,{}),order)
