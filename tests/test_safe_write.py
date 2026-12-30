# -*- coding: utf-8 -*-
"""safe_write: o arquivo que existia sobrevive a uma gravacao que falha."""
import os
import stat
import tempfile
import unittest
from unittest import mock

import safe_write


class SafeWriteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.path = os.path.join(self.folder, "livro.pgn")

    def read(self):
        with open(self.path, "rb") as file_obj:
            return file_obj.read()

    def test_writes_and_replaces(self):
        safe_write.write_text(self.path, "ação\n", newline="\n")
        safe_write.write_text(self.path, "outra\n", newline="\n")
        self.assertEqual(self.read(), "outra\n".encode("utf-8"))
        self.assertEqual(os.listdir(self.folder), ["livro.pgn"])

    def test_folder_is_created_once(self):
        path = os.path.join(self.folder, "a", "b", "livro.pgn")
        for _time in range(2):
            safe_write.ensure_folder(path)
            safe_write.write_text(path, "x")
        self.assertTrue(os.path.isfile(path))

    def test_failure_keeps_the_old_file_and_leaves_no_draft(self):
        safe_write.write_text(self.path, "original")
        with self.assertRaises(OSError):
            with safe_write.replacing(self.path) as draft:
                self.assertTrue(draft.endswith(".pgn"))
                with open(draft, "w", encoding="utf-8") as file_obj:
                    file_obj.write("meta")
                raise OSError("disco cheio")
        self.assertEqual(self.read(), b"original")
        self.assertEqual(os.listdir(self.folder), ["livro.pgn"])

    def test_file_open_in_another_program_is_still_written(self):
        safe_write.write_text(self.path, "original")
        with open(self.path, encoding="utf-8"):
            safe_write.write_text(self.path, "novo")
        self.assertEqual(self.read(), b"novo")
        self.assertEqual(os.listdir(self.folder), ["livro.pgn"])

    def test_waits_for_a_program_that_holds_the_file_for_a_moment(self):
        safe_write.write_text(self.path, "original")
        swap = mock.Mock(side_effect=[PermissionError(), None])
        with mock.patch.object(safe_write.os, "replace", swap), mock.patch.object(safe_write.shutil, "copyfile") as copy:
            safe_write.write_text(self.path, "novo")
        self.assertEqual(swap.call_count, 2)
        copy.assert_not_called()

    def test_read_only_file_is_an_error(self):
        safe_write.write_text(self.path, "original")
        os.chmod(self.path, stat.S_IREAD)
        self.addCleanup(os.chmod, self.path, stat.S_IWRITE)
        with self.assertRaises(PermissionError):
            safe_write.write_text(self.path, "novo")
        self.assertEqual(self.read(), b"original")
        self.assertEqual(os.listdir(self.folder), ["livro.pgn"])


if __name__ == "__main__":
    unittest.main()
