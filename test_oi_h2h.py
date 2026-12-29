import unittest
from datetime import date, timedelta
from types import SimpleNamespace

from nar_history import NarHistory
import oi_h2h as h2h


class RematchTest(unittest.TestCase):
    day = date(2026,12,29)

    def history(self, trials):
        rows = []
        for days, gap, distance, birth in trials:
            day = self.day - timedelta(days=days)
            key = ("大井",day,1)
            for u in (1,2):
                rows.append(SimpleNamespace(horse=str(u), umaban=u, race_key=key, day=day,
                    place="大井", dist=distance, rno=1, birth=birth if u==1 else "20200101",
                    rank=(2 if gap>0 else 1) if u==1 else (1 if gap>0 else 2),
                    time_sec=(71.1+gap if u==1 else 71.1)))
        return h2h.collect(NarHistory({},rows),self.day,1200,1,{"1":"1","2":"2"})

    def test_time_and_distance(self):
        rows = [(90,.3,1200,'a'),(20,.8,1200,'a'),(4,-.1,1400,'a'),(0,-.1,1200,'a')]
        self.assertEqual(self.history(rows),{'1':[('2',3,8)]})
        self.assertFalse(self.history(rows+[(3,-.1,1200,'a')]))
        self.assertFalse(self.history(rows[1:]+[(91,.3,1200,'a')]))
        self.assertFalse(self.history(rows[1:]+[(89,.3,1200,'b')]))
        self.assertFalse(self.history(rows+[(1,.2,1200,'a')]))

    def grade(self, old, margins, points=36, opponent='B', keep=False, scratched=False):
        names = {'1':'甲','2':'乙'}
        horses = {'1':dict(oi_h2h_protected=keep),'2':dict(scratched=scratched)}
        scores = {'1':{'oi_losses':[('2',*margins)]},'2':{}}
        grades = {'甲':old,'乙':opponent}
        result = h2h.review(grades,horses,scores,names,{'1':points,'2':60})
        self.assertEqual(grades['甲'],old)
        if result['甲']!=old:
            self.assertIn('2連敗',scores['1']['boundary_note'])
        return result['甲']

    def test_c_thresholds_and_no_cascade(self):
        self.assertEqual(self.grade('C',(3,8)),'D')
        self.assertEqual(self.grade('C',(8,3)),'C')
        self.assertEqual(self.grade('C',(3,3),35),'D')
        self.assertEqual(self.grade('C',(2,8),35),'C')
        self.assertEqual(self.grade('C',(10,10),18),'D')

    def test_d_requires_strong_opponent(self):
        self.assertEqual(self.grade('D',(8,8)),'E')
        self.assertEqual(self.grade('D',(7,8)),'D')
        self.assertEqual(self.grade('D',(8,8),opponent='C'),'D')
        for grade in 'SABE':
            self.assertEqual(self.grade(grade,(10,10)),grade)

    def test_no_penalty(self):
        self.assertEqual(self.grade('D',(9,9),keep=True),'D')
        self.assertEqual(self.grade('C',(9,9),scratched=True),'C')
        proj={'1':{'lead':.4},'2':{'lead':0},'3':{'lead':-.1}}
        self.assertEqual(h2h.protected(proj,{'3':(2,''),'2':(-2,'')}),{'1','3'})
        proj['1']['lead']=.39
        self.assertEqual(h2h.protected(proj,{}),set())
