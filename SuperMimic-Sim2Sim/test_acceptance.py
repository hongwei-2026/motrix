"""Regression checks for relaxed acceptance without accepting partial rollouts."""

import copy
import json
import unittest
from pathlib import Path

from acceptance import validate


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.result = json.loads(
            (Path(__file__).parent / "results/preview_noise_seed11.json").read_text()
        )

    def test_completed_39_of_40_passes_relaxed_only(self):
        self.assertFalse(validate(self.result, minimum_success_rate=0.975))
        self.assertTrue(validate(self.result))

    def test_incomplete_failed_clip_is_rejected(self):
        result = copy.deepcopy(self.result)
        failed = next(row for row in result["per_clip"].values() if row["failed"])
        failed.update(failed=False, incomplete=True)
        result.update(failed_clips=0, incomplete_clips=1)
        self.assertTrue(validate(result, minimum_success_rate=0.975))

    def test_nonfinite_metrics_are_rejected(self):
        next(iter(self.result["per_clip"].values()))["root_rmse_m"] = float("nan")
        self.assertTrue(validate(self.result, minimum_success_rate=0.975))

    def test_early_screening_is_rejected(self):
        self.result["screening_rejected_early"] = True
        self.assertTrue(validate(self.result, minimum_success_rate=0.975))


if __name__ == "__main__":
    unittest.main()
