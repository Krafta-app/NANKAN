import unittest
import nankan_review as nr
import nankan_tactics as nt


class ReviewTests(unittest.TestCase):
    def test_lead_pair(self):
        order = list("1234567")
        model = {"h": {u: [score] for u, score in zip(order, [.5,.2,.24,.3,0,0,.99])}}
        self.assertEqual(nr.lead_pair(order, model, model), ["1","2"])
        new = {"h": {"2":[.2], "3":[.24], "4":[.5], "7":[.99]}}
        self.assertEqual(nr.lead_pair(order, model, new), ["1","4"])
        self.assertEqual(nr.lead_pair(order, model, {"h":{}}), ["1","2"])
        self.assertEqual(nr.lead_pair(order[:1], model, new), ["1"])
        self.assertEqual(order, list("1234567"))

    def test_conditions(self):
        def reason(dist, places, points, past, score=0):
            return nr.rescue({'review_d':(dist, [[1,5,8,r,d] for r,d in past],places,score)},points)
        self.assertTrue(reason(2000,2,28,[(9,1650)]))
        self.assertFalse(reason(2000,0,28,[(9,1650)]))
        self.assertFalse(reason(1600,2,28,[(9,1200)]))
        self.assertTrue(reason(1200,0,30,[(12,1200),(4,1000),(3,1200)]))
        self.assertFalse(reason(1200,0,29,[(12,1200),(3,1200)]))
        self.assertFalse(reason(1200,0,18,[(10,1200),(15,1200)],.199))
        self.assertTrue(reason(1200,0,18,[(10,1200),(15,1200)],.20))

    def test_locked_d_only(self):
        h={k:dict(tactic_rank=8,tactic_merit=0,tactic_place=.01,
                  review_d=(1200,[],0,.22)) for k in 'SABCDE'}
        g={k:k for k in h}
        scores={k:dict(boundary_note='同距離で2連敗') for k in g}
        totals = dict(S=70, A=65, B=52, C=35, D=28, E=12)
        new=nt.review(g,g,h,scores,g,totals)
        self.assertEqual(new,dict(g,D='C'))
        self.assertTrue(scores['D']['boundary_note'].startswith('D→C'))

    def test_separate_confidence(self):
        m=dict(pace=.2,classes=[.2,.5,.3],h={'1':[.5],'2':[.25]})
        self.assertEqual(nr.confidence(['1','2'],'M',0,m),'展開信頼度　ペース M・中　逃げ 優勢')
        self.assertIn('S・高　逃げ 混戦',nr.confidence(['2','1'],'S',-.65,m))
        self.assertIn('H・低　逃げ 保留',nr.confidence(['3','1'],'H',.45,m))

    def test_before_race_only(self):
        self.assertEqual(nr.before([(1,3),(2,1),(3,4),(3,5),(4,1)],3,1),[(2,1)])
        self.assertEqual(nr.before([(3,4),(3,5),(4,1)],3,9),[])
        self.assertEqual(nr.rider_stats({'山田':[(5,1,1,1)]},'山田太郎',5),nr.rider_stats({},'山田太郎',5))

    def test_model_artifact(self):
        self.assertEqual(set(nr.weights()), {'horse','pace','class'})
        self.assertEqual(len(nt.infer('horse',[0]*97,nr.weights())),4)
