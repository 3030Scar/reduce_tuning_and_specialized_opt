import unittest

from runner.reduce_harness.identity import content_id


class IdentityTests(unittest.TestCase):
    def test_hash_is_deterministic_and_order_independent(self) -> None:
        left = content_id("case", {"b": 2, "a": 1, "created_at": "old"})
        right = content_id("case", {"a": 1, "created_at": "new", "b": 2})
        self.assertEqual(left, right)


if __name__ == "__main__":
    unittest.main()
