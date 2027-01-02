from pathlib import Path
import tempfile
import unittest

import gix


@unittest.skipUnless("dirwalk" in gix.build_features(), "dirwalk feature disabled")
class DirwalkTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)
        self.repo = gix.init(self.path, options=gix.OpenOptions.isolated())

    def test_walk_outcome_and_ignore_classification(self):
        (self.path / ".gitignore").write_bytes(b"*.log\n")
        (self.path / "untracked").write_bytes(b"content")
        (self.path / "ignored.log").write_bytes(b"content")
        index = self.repo.index_or_empty()
        options = self.repo.dirwalk_options().emit_ignored("matching").emit_untracked("matching")
        progress = gix.Progress()
        walk = self.repo.dirwalk_iter(index, [], options, progress=progress)
        entries = {item.entry.rela_path: item.entry for item in walk}
        self.assertEqual(entries[b"untracked"].status, "Untracked")
        self.assertIn("Ignored", entries[b"ignored.log"].status)
        outcome = walk.into_outcome()
        self.assertIsNotNone(outcome)
        self.assertEqual(len(outcome.index), 0)
        self.assertEqual(outcome.traversal_root, self.path)
        self.assertGreaterEqual(outcome.dirwalk.read_dir_calls, 1)
        self.assertTrue(outcome.pathspec.is_included("untracked", False))
        self.assertTrue(outcome.excludes.at_entry("ignored.log").is_excluded())

    def test_pathspec_and_early_close(self):
        (self.path / "keep").write_bytes(b"yes")
        (self.path / "skip").write_bytes(b"no")
        index = self.repo.index_or_empty()
        with self.repo.dirwalk_iter(index, ["keep"], self.repo.dirwalk_options()) as walk:
            self.assertEqual([item.entry.rela_path for item in walk], [b"keep"])
        walk = self.repo.dirwalk_iter(index, [], self.repo.dirwalk_options())
        walk.close()
        self.assertEqual(list(walk), [])
        with self.assertRaises(ValueError):
            self.repo.dirwalk_options().emit_ignored("invalid")

    def test_emit_collapsed_controls_directory_members(self):
        (self.path / "bundle").mkdir()
        (self.path / "bundle" / "child").touch()
        index = self.repo.index_or_empty()
        base = self.repo.dirwalk_options().emit_untracked("collapse_directory")
        cases = (
            (False, {b"bundle": None}),
            (True, {b"bundle": None, b"bundle/child": "Untracked"}),
        )
        for toggle, expected in cases:
            with self.subTest(toggle=toggle):
                options = base.emit_collapsed(toggle).emit_tracked(False)
                with self.repo.dirwalk_iter(index, [], options) as walk:
                    self.assertEqual(
                        {item.entry.rela_path: item.collapsed_directory_status for item in walk}, expected,
                    )
                    self.assertEqual(walk.into_outcome().dirwalk.returned_entries, len(expected))
                if "status" in gix.build_features():
                    status = self.repo.status().dirwalk_options(options)
                    for items in (status.into_iter(), status.into_index_worktree_iter()):
                        with items:
                            self.assertEqual(
                                {item.location(): item.details["collapsed_directory_status"] for item in items}, expected,
                            )
        for mode in (None, "all", "on_status_mismatch"):
            with self.subTest(mode=mode), self.assertRaises(TypeError):
                base.emit_collapsed(mode)


if __name__ == "__main__":
    unittest.main()
