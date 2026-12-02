import unittest

from kit.changes import apply_edits


class ChangeTests(unittest.TestCase):
    def test_fictional_instance_applies_ordered_edits(self):
        files = {"seed/constitution.txt": "Moss keeps records.\n", "tools/check.py": "return 1"}
        result = apply_edits("garden-r1", "garden-r1", files, [
            {"path": "seed/constitution.txt", "old": "records", "new": "careful records"},
            {"path": "tools/check.py", "old": "return 1", "new": "return 2"},
        ])
        self.assertEqual(result, {"seed/constitution.txt": "Moss keeps careful records.\n",
                                  "tools/check.py": "return 2"})

    def test_rejects_mismatch_ambiguity_scope_and_oversize_atomically(self):
        cases = [
            lambda: apply_edits("r1", "r2", {"a.txt": "x"}, [{"path": "a.txt", "old": "x", "new": "y"}]),
            lambda: apply_edits("r1", "r1", {"a.txt": "xx"}, [{"path": "a.txt", "old": "x", "new": "y"}]),
            lambda: apply_edits("r1", "r1", {"a.txt": "x"}, [{"path": "../a.txt", "old": "x", "new": "y"}]),
            lambda: apply_edits("r1", "r1", {"a.txt": "x"}, [{"path": "a.txt", "old": "x", "new": "x"}]),
            lambda: apply_edits("r1", "r1", {"a.txt": "x"}, [{"path": "b.txt", "old": "x", "new": "y"}]),
            lambda: apply_edits("r1", "r1", {"a.txt": "x"}, [{"path": "a.txt", "old": "", "new": "y"}]),
        ]
        for case in cases:
            with self.assertRaises(ValueError):
                case()
        with self.assertRaises(ValueError):
            apply_edits("r1", "r1", {"a.txt": "x"},
                        [{"path": "a.txt", "old": "x", "new": "y"},
                         {"path": "a.txt", "old": "y", "new": "x"}])
        with self.assertRaises(ValueError):
            apply_edits("r1", "r1", {"a.txt": "ababa"},
                        [{"path": "a.txt", "old": "aba", "new": "x"}])


if __name__ == "__main__":
    unittest.main()
