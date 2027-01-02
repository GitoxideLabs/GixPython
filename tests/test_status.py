from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shlex
import sys
import tempfile
import unittest

import gix


@unittest.skipUnless("status" in gix.build_features(), "status feature disabled")
class StatusTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)
        self.repo = gix.init(self.path, options=gix.OpenOptions.isolated())
        signature = gix.Signature("Test", "test@example.com", 1700000000)
        self.blob = self.repo.write_blob(b"before\n")
        with self.repo.empty_tree().edit() as editor:
            editor.upsert("tracked", "blob", self.blob)
            self.tree = self.repo.find_tree(editor.write())
        self.repo.commit_as(signature, signature, "HEAD", "initial", self.tree)
        self.repo.index_from_tree(self.tree).write()
        (self.path / "tracked").write_bytes(b"before\n")

    def test_clean_status_outcome_can_refresh_index_metadata(self):
        progress = gix.Progress()
        cursor = self.repo.status(progress).into_iter()
        self.assertEqual(progress.state, "idle")
        self.assertIsNone(cursor.outcome_mut())
        self.assertEqual(list(cursor), [])
        self.assertEqual(progress.state, "succeeded")
        outcome = cursor.outcome_mut()
        self.assertIsNotNone(outcome)
        self.assertEqual(len(outcome.worktree_index), 1)
        self.assertTrue(outcome.has_changes())
        self.assertTrue(outcome.write_changes())
        self.assertFalse(outcome.has_changes())
        self.assertFalse(outcome.write_changes())
        self.assertFalse(self.repo.is_dirty())
        self.assertIsNotNone(cursor.into_outcome())
        self.assertIsNone(cursor.outcome_mut())

    def test_staged_and_worktree_changes_retain_details(self):
        staged = self.repo.write_blob(b"staged\n")
        index = self.repo.open_index()
        index.entry_mut_by_path_and_stage("tracked", 0).id = staged
        index.write()
        (self.path / "tracked").write_bytes(b"working\n")
        (self.path / "untracked").write_bytes(b"new\n")
        items = list(self.repo.status().untracked_files("files").into_iter())
        staged_item = next(item for item in items if item.kind == "TreeIndex")
        self.assertEqual(staged_item.location(), b"tracked")
        self.assertEqual(staged_item.details["previous_id"], self.blob)
        self.assertEqual(staged_item.details["id"], staged)
        self.assertEqual(staged_item.summary(), "Modified")
        worktree = next(item for item in items if item.kind == "IndexWorktree" and item.location() == b"tracked")
        self.assertEqual(worktree.summary(), "Modified")
        self.assertEqual(worktree.details["entry"].id, staged)
        self.assertTrue(worktree.details["status"]["content_changed"])
        self.assertTrue(any(item.location() == b"untracked" and item.summary() == "Added" for item in items))
        self.assertTrue(self.repo.is_dirty())
        tracked_only = list(self.repo.status().untracked_files("none").into_index_worktree_iter())
        self.assertEqual([(item.kind, item.location()) for item in tracked_only], [("IndexWorktree", b"tracked")])

    def test_pathspec_ignored_and_precancelled_status(self):
        (self.path / ".gitignore").write_text("ignored\n")
        (self.path / "ignored").write_text("hidden")
        default = list(self.repo.status().into_iter(["ignored"]))
        self.assertEqual(default, [])
        ignored = list(self.repo.status().dirwalk_options(emit_ignored=True).into_iter(["ignored"]))
        self.assertEqual(len(ignored), 1)
        self.assertIsNone(ignored[0].summary())
        self.assertTrue(ignored[0].details["entry"]["status"].startswith("Ignored"))
        options = self.repo.dirwalk_options().emit_ignored("matching")
        native = list(self.repo.status().dirwalk_options(options).into_iter(["ignored"]))
        self.assertEqual([item.location() for item in native], [item.location() for item in ignored])
        progress = gix.Progress()
        token = gix.CancellationToken()
        token.cancel()
        cursor = self.repo.status(progress, cancel=token).into_iter()
        with self.assertRaises(gix.CancelledError):
            next(cursor)
        self.assertEqual(progress.state, "idle")
        self.assertIsNone(cursor.into_outcome())

    def test_collapsed_members_are_rewrite_candidates_when_emitted(self):
        bundle = self.path / "bundle"
        bundle.mkdir()
        (self.path / "tracked").rename(bundle / "moved")
        options = self.repo.dirwalk_options().emit_untracked("collapse_directory")
        status = self.repo.status().index_worktree_rewrites(gix.Rewrites())
        summary_only = status.dirwalk_options(options.emit_collapsed(False))
        with_members = status.dirwalk_options(options.emit_collapsed(True))
        for scan in ("into_iter", "into_index_worktree_iter"):
            with self.subTest(scan=scan):
                self.assertEqual(
                    {(item.location(), item.summary()) for item in getattr(summary_only, scan)()},
                    {(b"bundle", "Added"), (b"tracked", "Removed")},
                )
                self.assertEqual(
                    {(item.location(), item.summary()) for item in getattr(with_members, scan)()},
                    {(b"bundle", "Added"), (b"bundle/moved", "Renamed")},
                )
        (self.path / "visible").write_bytes((bundle / "moved").read_bytes())
        self.assertEqual(
            {(item.location(), item.summary()) for item in summary_only.into_iter()},
            {(b"bundle", "Added"), (b"visible", "Renamed")},
        )

    def test_stat_only_entry_can_be_a_copy_source(self):
        bundle = self.path / "bundle"
        bundle.mkdir()
        (bundle / "copy").write_bytes((self.path / "tracked").read_bytes())
        options = self.repo.dirwalk_options().emit_untracked("collapse_directory").emit_collapsed(True)
        status = self.repo.status().index_worktree_rewrites(gix.Rewrites(copies=True)).dirwalk_options(options)
        for scan in ("into_iter", "into_index_worktree_iter"):
            with self.subTest(scan=scan):
                cursor = getattr(status, scan)()
                items = {item.location(): item for item in cursor}
                self.assertEqual(
                    {path: item.summary() for path, item in items.items()},
                    {b"bundle": "Added", b"bundle/copy": "Copied"},
                )
                source = items[b"bundle/copy"].details["source"]
                self.assertEqual(source["source_rela_path"], b"tracked")
                self.assertEqual(source["source_status"]["kind"], "NeedsUpdate")
                self.assertTrue(cursor.outcome_mut().has_changes())

    @unittest.skipIf(os.name == "nt", "test filter uses POSIX shell quoting")
    def test_staged_status_streams_before_worktree_rewrites(self):
        index = self.repo.open_index()
        index.entry_mut_by_path_and_stage("tracked", 0).id = self.repo.write_blob(b"staged\n")
        index.write()
        (self.path / "tracked").unlink()
        (self.path / "candidate").write_bytes(b"staged\n")
        (self.path / ".gitattributes").write_text("candidate filter=wait\n")
        release = self.path / "release"
        script = self.path / "filter.py"
        script.write_text(
            "import pathlib, sys, time\n"
            "while not pathlib.Path(sys.argv[1]).exists():\n"
            "    time.sleep(0.01)\n"
            "sys.stdout.buffer.write(sys.stdin.buffer.read())\n"
        )
        command = shlex.join([sys.executable, str(script), str(release)])
        with self.repo.config_snapshot_mut() as config:
            config.set_raw_value("filter.wait.clean", command)
            config.set_raw_value("filter.wait.required", "true")
        options = self.repo.dirwalk_options().emit_collapsed(True)
        status = self.repo.status().index_worktree_rewrites(gix.Rewrites()).dirwalk_options(options)
        with status.into_iter() as cursor, ThreadPoolExecutor(max_workers=1) as executor:
            try:
                staged = executor.submit(next, cursor).result(timeout=5)
                self.assertEqual((staged.kind, staged.location()), ("TreeIndex", b"tracked"))
            finally:
                release.touch()
            self.assertIn((b"candidate", "Renamed"), [(item.location(), item.summary()) for item in cursor])


if __name__ == "__main__":
    unittest.main()
