import unittest
import kawasaki_sab as ks


class TestKawasakiSAB(unittest.TestCase):
    def setUp(self):
        self.h = {str(i): dict(name='馬'+str(i), tactic_rank=i, tactic_place=.36,
            form_estimate=.38, review_d=(1400, [[1,3,10,3]], 1, .35),
            hist=[dict(field_size=10, rank=3, pop=2)]*3) for i in range(1,11)}
        self.names = {u:h['name'] for u,h in self.h.items()}
        self.g = {name:grade for name,grade in zip(self.names.values(),'AAAABBCDES')}
        self.s = {u:dict(grade_kind='通常戦', jockey_p_base=9, days_since_start=30,
                    common_speed_rank=int(u)) for u in self.h}
        self.p = {u:50 for u in self.h}

    def apply(self, locks=()):
        return ks.apply(self.g, self.h, self.s, self.names, self.p, locks)

    def test_agreement_and_wins(self):
        self.h['1'].update(form_estimate=.77, tactic_place=.68, review_d=(1400,[[1,1]],0,.74))
        for u in ('2','3'):
            self.h[u].update(form_estimate=.80, tactic_place=.55, review_d=(1400,[[1,1]],0,.57),
                             hist=[dict(field_size=12,rank=1,pop=1)]*3)
        self.s['3']['days_since_start'] = 61
        result = self.apply()
        self.assertEqual(list(result.values()), list('SSABBBCDES'))
        self.assertIn('3勝', self.s['2']['sab_note'])
        self.assertEqual(self.g['馬1'],'A')
        self.assertEqual(self.apply(),result)
        self.assertEqual(set(self.p.values()),{50})

    def test_only_with_full_support(self):
        for u in ('5','6'):
            self.h[u].update(form_estimate=.1, tactic_place=.18, review_d=(1400,[[1,8]],0,.22),
                             hist=[dict(field_size=10,rank=8,pop=9)]*3)
            self.s[u].update(jockey_p_base=3)
            self.p[u]=32
        self.s['6']['common_speed_rank']=0
        self.assertEqual(self.apply()['馬5'],'C')
        self.assertEqual(self.apply()['馬6'],'B')
        self.s['5']['common_speed_rank']=2
        self.assertEqual(self.apply()['馬5'],'B')
        self.s['5'].update(common_speed_rank=7, jockey_p_base=6)
        self.assertEqual(self.apply()['馬5'],'B')
        self.s['5']['jockey_p_base']=3
        self.h['5']['hist']=self.h['5']['hist'][:1]
        self.assertEqual(self.apply()['馬5'],'B')

    def test_no_move_for_incomplete_or_protected(self):
        for field in ['review_d','tactic_place','form_estimate','hist']:
            value=self.h['1'].pop(field)
            self.assertEqual(self.apply()['馬1'],'A')
            self.h['1'][field]=value
        self.s['1']['grade_reasons']=['直接対決']
        self.s['2']['kawasaki_note']='以前のB・C境界'
        self.s['3']['grade_kind']='新馬戦'
        self.h['4']['scratched']=True
        self.assertEqual(self.apply(),self.g)

    def test_lock_chain(self):
        self.s['3']['grade_reasons']=['前走騎手が他馬に騎乗']
        locks=[dict(winner='馬1',loser='馬2'),dict(winner='馬2',loser='馬3')]
        self.assertEqual(list(self.apply(locks).values())[:4],list('AAAB'))
        self.assertNotIn('sab_note',self.s['1'])
