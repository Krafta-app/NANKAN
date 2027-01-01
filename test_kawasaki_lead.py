import unittest

from kawasaki_lead import adjust


class LeadTest(unittest.TestCase):
    def setUp(self):
        self.order = ["1", "2", "3", "4"]
        self.model = {"h": {"1": [.4], "2": [.3], "3": [.35], "4": [.8]}}
        self.review = {"h": {"1": [.4], "2": [.45], "3": [.5], "4": [.8]}}
        self.horses = {u: {"hist": [{"pas":"1-2"}, {"pas":"3-3"}], "rider_rates": {
            "lead": {"active": True, "n": 20, "delta": 0.},
            "front": {"active": True, "n": 40, "delta": .02*int(u)}}}
            for u in self.order}

    def result(self):
        return adjust(self.order, self.horses, self.model, self.review)

    def test_promote_only_in_initial_three_without_mutation(self):
        self.assertEqual(self.result(), ["3", "1", "2", "4"])
        self.assertEqual(self.order, ["1", "2", "3", "4"])

    def test_requires_trend_advantage_and_model_advantage(self):
        self.horses["3"]["rider_rates"]["lead"]["delta"] = -.07
        self.assertEqual(self.result()[0], "2")
        self.review["h"]["2"][0] = .4
        self.assertEqual(self.result(), self.order)

    def test_disabled_without_prior_or_two_recent_leads(self):
        self.horses["1"]["hist"] = [{"pas": "1-1"}]
        self.assertEqual(self.result(), self.order)
        self.horses["1"]["hist"].append({"pas":"1-4"})
        self.assertEqual(self.result(), self.order)
        self.horses["1"]["hist"][1]["pas"] = ""
        self.assertEqual(self.result(), self.order)

    def test_inactive_and_small_samples_do_not_promote(self):
        self.horses["2"]["rider_rates"]["front"]["active"] = False
        self.horses["3"]["rider_rates"]["front"]["n"] = 11
        self.assertEqual(self.result(), self.order)

    def test_missing_or_scratched_horse_never_moves(self):
        self.horses["3"]["scratched"] = True
        self.horses["2"].pop("rider_rates")
        self.assertEqual(self.result(), self.order)
        self.assertEqual(adjust(self.order, self.horses, None, None), self.order)

    def test_missing_leader_profile_blocks_change(self):
        self.horses["1"].pop("rider_rates")
        self.assertEqual(self.result(), self.order)
        self.assertEqual(adjust([], {}, None, None), [])
