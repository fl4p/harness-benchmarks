"""Offline checks for reading plain or zstd-compressed delegate archives."""

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import archive
from archive import digest


def compress(data):
    if archive._zstd is not None:
        return archive._zstd.compress(data)
    return subprocess.run(
        ["zstd", "-q", "-c"], input=data, capture_output=True, check=True
    ).stdout


class Archive(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def plain(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def compressed(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        Path(str(path) + ".zst").write_bytes(compress(data))
        return path

    def test_form_swapped_during_read_and_path_errors(self):
        path = self.compressed("events.jsonl", b"packed\n")

        def restored(_):
            path.write_bytes(b"plain\n")
            Path(str(path) + ".zst").unlink()
            raise FileNotFoundError

        with patch.object(archive, "_decompress", restored):
            self.assertEqual(archive.read_bytes(path), b"plain\n")
        with self.assertRaises(NotADirectoryError):
            archive.read_bytes(path / "events.jsonl")

    def test_plain_read(self):
        path = self.plain("events.jsonl", b'{"a":1}\n')
        self.assertTrue(archive.exists(path))
        self.assertEqual(archive.read_bytes(path), b'{"a":1}\n')
        with archive.open_text(path) as stream:
            self.assertEqual(stream.read(), '{"a":1}\n')

    def test_compressed_only_read(self):
        path = self.compressed("events.jsonl", b'{"a":1}\n')
        self.assertFalse(path.exists())
        self.assertTrue(archive.exists(path))
        self.assertEqual(archive.read_bytes(path), b'{"a":1}\n')
        with archive.open_text(path) as stream:
            self.assertEqual(stream.read(), '{"a":1}\n')

    def test_plain_wins_when_both_exist(self):
        path = self.plain("events.jsonl", b"plain\n")
        Path(str(path) + ".zst").write_bytes(compress(b"compressed\n"))
        self.assertEqual(archive.read_bytes(path), b"plain\n")
        with archive.open_text(path) as stream:
            self.assertEqual(stream.read(), "plain\n")

    def test_missing_names_plain_path(self):
        path = self.root / "missing" / "events.jsonl"
        self.assertFalse(archive.exists(path))
        with self.assertRaises(FileNotFoundError) as raised:
            archive.read_bytes(path)
        self.assertIn(str(path), str(raised.exception))
        with self.assertRaises(FileNotFoundError) as raised:
            with archive.open_text(path):
                pass
        self.assertIn(str(path), str(raised.exception))

    def test_digest_of_compressed_matches_original_bytes(self):
        data = b'{"kind":"request"}\n' * 3
        path = self.compressed("trace/requests.jsonl", data)
        self.assertEqual(digest(path), hashlib.sha256(data).hexdigest())

    def test_open_text_iterates_compressed_jsonl(self):
        rows = [dict(kind="request", n=1), dict(kind="response", n=1)]
        data = "".join(json.dumps(row) + "\n" for row in rows).encode()
        path = self.compressed("trace/requests.jsonl", data)
        with archive.open_text(path) as stream:
            self.assertEqual([json.loads(line) for line in stream], rows)

    def test_zstd_cli_fallback(self):
        data = b'{"type":"model_call"}\n'
        path = self.compressed("events.jsonl", data)
        with patch.object(archive, "_zstd", None):
            self.assertEqual(archive.read_bytes(path), data)
            with archive.open_text(path) as stream:
                self.assertEqual(stream.read(), data.decode())

    def test_missing_zstd_cli_has_clear_error(self):
        path = self.compressed("events.jsonl", b"data\n")
        with (
            patch.object(archive, "_zstd", None),
            patch.object(archive.shutil, "which", return_value=None),
        ):
            with self.assertRaisesRegex(RuntimeError, "zstd"):
                archive.read_bytes(path)


if __name__ == "__main__":
    unittest.main()
