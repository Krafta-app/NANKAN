import unittest
from race_confidence import coverage
import keiba_bot as kb


class CoverageTests(unittest.TestCase):
    def test_boundaries(self):
        upper = [('A', 70, None, None)] * 3
        lower = [('C', 60, 9, 59)] * 3
        self.assertEqual(coverage(upper + lower).score, 55)
        self.assertEqual(coverage(upper + lower).level, '高')
        self.assertEqual(coverage(upper[:2] + lower).score, 0)
        self.assertEqual(coverage(upper).score, 100)
        self.assertIsNone(coverage(upper + [('無', 50, None, None)]))
        self.assertEqual(coverage(upper + [('D', 100, 10, 60)] * 3).score, 30)

    def test_summary(self):
        horses = {str(i): dict(name=n, display_power='P:不明(前P:12)') for i,n in enumerate('甲乙丙丁')}
        horses['3']['display_power'] = 'P:10(勝12%)'
        scores = {i:dict(score_5=60, days_since_start=60 if i=='3' else None) for i in horses}
        text = kb.build_evaluation_list(dict(zip('甲乙丙丁','ABCD')), horses, scores)
        self.assertIn('上位評価の信頼度 低（0点）', text)
        self.assertIn('C以下に騎手P10以上1頭', text)
        self.assertIn('60日以上の間隔はC以下1頭', text)
