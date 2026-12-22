import unittest
from pace_intent import order_front


class UrawaFrontTest(unittest.TestCase):
    def test_switch_and_guards(self):
        for course, comments, patterns, expected in [
            ("浦和", {}, {}, 2), ("川崎", {}, {}, 1),
            ("浦和", {1:"逃げたい"}, {}, 1), ("浦和", {2:"控える"}, {}, 1),
            ("浦和", {}, {2:{"番手":"◯","逃げ":"✕"}}, 1),
        ]:
            runners = [dict(umaban=i, est_pos=i, raw_speed_avg=65-i*5,
                            hist=[dict(pas=str(pos), rank="1" if i==1 else "5") for pos in positions])
                       for i, positions in [(1,[5,4,1,1,1]),(2,[1,3,5])]]
            order_front(runners, {i:dict(uma_id=i) for i in [1,2]}, comments, patterns, 1400, course=course)
            self.assertEqual(runners[0]["umaban"], expected)
            self.assertTrue(runners[0]["solo_column"])
            self.assertNotIn("solo_column", runners[1])
