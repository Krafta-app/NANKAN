"""逃げ候補を見直しても、前3頭の集合は維持する。"""
import unittest

from sequence_model import refine_leader


class LeadChoiceTest(unittest.TestCase):
    def setUp(self):
        self.order = ['3', '6', '1', '2', '4', '5']
        self.horses = {u: {'hist': [{'pas': '2-1'}] * 3} for u in self.order}
        self.pred = {u: [.2] * 7 for u in self.order}
        self.base = {'h': {u: [.2, .4] for u in self.order}}

    def choose(self, order):
        previous = list(order)
        result = refine_leader(self.order, order, self.horses, self.base, self.base, self.pred)
        self.assertEqual(previous, order)
        self.assertEqual(set(previous[:3]), set(result[:3]))
        self.assertEqual(previous[3:], result[3:])
        return result[0]

    def test_outside_second_and_inside(self):
        self.assertEqual(self.choose(list('631245')), '3')
        self.order = list('361245')
        self.assertEqual(self.choose(list('136245')), '1')
        self.order = list('631245')
        self.assertEqual(self.choose(list('361245')), '3')

    def test_repeated_lead_needs_complete_records(self):
        self.horses['1']['hist'] = [{'pas': '1-2'}] * 3
        self.assertEqual(self.choose(list('136245')), '3')
        self.horses['3']['hist'][1] = {'pas': '-1'}
        self.assertEqual(self.choose(list('136245')), '1')

    def test_fourth_and_later_are_fixed(self):
        self.assertEqual(self.choose(list('612345')), '6')
        self.base['h']['4'][0] = .99
        self.assertEqual(self.choose(list('361245')), '3')

    def test_never_led_and_both_models(self):
        self.base['h']['1'][0] = .36
        self.assertEqual(self.choose(self.order), '1')
        self.pred['1'][5] = .05
        self.assertEqual(self.choose(self.order), '3')
        self.pred['1'][5] = .4
        self.horses['3']['hist'] = [{'pas': '2-1'}] * 2
        self.assertEqual(self.choose(self.order), '3')
        self.horses['3']['hist'].append({'pas': '1-2'})
        self.assertEqual(self.choose(self.order), '3')

    def test_skip_missing_and_withdrawn(self):
        del self.pred['6']
        self.assertEqual(self.choose(list('631245')), '6')
        self.horses['6']['scratched'] = True
        self.base['h']['1'][0] = .36
        self.assertEqual(self.choose(self.order), '3')
