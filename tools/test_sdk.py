"""Offline protocol + package checks. Build release binaries before running."""
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
import secrets
from unittest.mock import patch
from zipfile import ZipFile
import plugin as sdk


def message(kind, **fields):
    raw = json.dumps(dict(type=kind, **fields)).encode()
    return struct.pack("<I", len(raw)) + raw


class Protocol(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.receipt = self.folder / "receipt.json"
        self.frame = self.folder / "frame-37.bin"
        self.frame.write_bytes(b"\0\xfffixture\n")
        self.capture = message("captured", request_id=1, capture_id=37, timestamp_us=33,
                               metadata={"payload": {"kind": "original-image"}},
                               asset={"sha256": sdk.hashlib.sha256(self.frame.read_bytes()).hexdigest(),
                                      "bytes": self.frame.stat().st_size})
        self.activate = message("activate")
        self.close = message("closing", pending_request_id=None)

    def run_peer(self, data, demo="capture_once", fail=False, **overrides):
        m = sdk.tomllib.loads((sdk.ROOT / "manifests" / (demo + ".toml")).read_text("utf-8"))
        start = dict(protocol_major=1, tool_id=m["id"], locale="en-US",
                     capabilities=m["capabilities"] + ["ui.locale", "session.closing"])
        start.update(overrides)
        exe = demo + (".exe" if os.name == "nt" else "")
        path = sdk.ROOT / "target" / "release" / exe
        result = subprocess.run([path, "--connect-stdio", self.folder], timeout=10, capture_output=True,
                                input=message("hello", **start) + data,
                                env={**os.environ, "DJSCOPE_PLUGIN_EXAMPLE_RECEIPT": str(self.receipt)})
        self.assertEqual(result.returncode != 0, fail, result.stderr)
        stream = io.BytesIO(result.stdout)
        replies = []
        while hdr := stream.read(4):
            n, = struct.unpack("<I", hdr)
            self.assertTrue(0 < n <= 65536)
            raw = stream.read(n)
            self.assertEqual(len(raw), n)
            replies.append(json.loads(raw))
        return replies

    def test_frame_and_language(self):
        raw = message("locale", request_id=1, locale="zh-CN") + message("locale", request_id=2, locale="ja-JP")
        r = self.run_peer(raw + self.activate * 2 + self.capture + self.close)
        self.assertEqual([m["type"] for m in r], ["ready", "locale_result", "locale_result", "capture", "received", "closing_ack"])
        self.assertEqual([m["outcome"] for m in r[1:3]], ["applied", "unsupported"])
        self.assertEqual(r[4]["capture_id"], 37)
        self.assertEqual(json.loads(self.receipt.read_bytes())["active_locale"], "zh-CN")

    def test_identity(self):
        r = self.run_peer(self.activate + self.capture + message("applied", request_id=2, capture_id=37,
                          result_id="token", timestamp_us=33) + self.close, "identity_lut")
        self.assertEqual([m["type"] for m in r], ["ready", "capture", "received", "apply", "closing_ack"])
        cube = (self.folder / "lut-2.cube").read_bytes()
        self.assertEqual(r[3]["asset"], {"bytes": len(cube), "sha256": sdk.hashlib.sha256(cube).hexdigest()})
        self.assertEqual(r[3]["output"], "input_color")
        self.assertEqual(json.loads(self.receipt.read_bytes())["result_id"], "token")

    def test_error_and_retry(self):
        r = self.run_peer(self.activate + message("error", request_id=1, code="NO_INPUT", message="") + self.activate)
        self.assertEqual([m["request_id"] for m in r[1:]], [1, 2])
        self.assertEqual(json.loads(self.receipt.read_bytes()), {"error": "NO_INPUT"})

    def test_handshake(self):
        for bad in (dict(protocol_major=2), dict(tool_id="org.other"), dict(capabilities=[])):
            self.assertEqual(self.run_peer(b"", fail=True, **bad), [])

    def test_eof_and_truncation(self):
        self.assertEqual(len(self.run_peer(b"")), 1)
        for bad in [b"\x04", struct.pack("<I", 5) + b"{}", bytes(4), struct.pack("<I", 65537)]:
            self.assertEqual(len(self.run_peer(bad, fail=True)), 1)

    def test_bad_frame_no_ack(self):
        self.frame.write_bytes(bytes(self.frame.stat().st_size))
        self.assertEqual(len(self.run_peer(self.activate + self.capture, fail=True)), 2)
        self.assertFalse(self.receipt.exists())


class Package(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.payload = self.dir / "payload"
        self.payload.mkdir()
        (self.payload / "capture_once.exe").write_bytes(b"fixture, never executed")
        self.path = self.dir / "example.djscopeplugin"
        self.body = (sdk.ROOT / "manifests/capture_once.toml").read_bytes()
        self.key = sdk.Ed25519PrivateKey.generate()

    def build(self):
        sdk.build(self.body, self.payload, "windows-x86_64", self.key, self.path)

    def test_encrypted_signing_key(self):
        keyfile = self.dir / "test.pem"
        password = secrets.token_urlsafe(32)
        with patch.object(sdk.getpass, "getpass", return_value=password):
            for args in (["keygen", str(keyfile)],
                         ["pack", "--manifest", str(sdk.ROOT / "manifests/capture_once.toml"),
                          "--payload", str(self.payload), "--target", "windows-x86_64",
                          "--key", str(keyfile), "--output", str(self.path)]):
                with patch.object(sdk.sys, "argv", ["plugin.py"] + args):
                    sdk.main()
            self.assertIn(b"BEGIN ENCRYPTED PRIVATE KEY", keyfile.read_bytes())
            pub = sdk.load_key(keyfile).public_key().public_bytes_raw()
            sdk.verify(self.path, sdk.fingerprint(pub), "windows-x86_64")

    def test_verify_and_pinning(self):
        self.build()
        self.assertEqual(sdk.verify(self.path)["id"], "com.example.capture-once")
        with self.assertRaises(ValueError):
            sdk.verify(self.path, "0" * 64)
        with self.assertRaises(ValueError):
            sdk.verify(self.path, target="macos-aarch64")
        with self.assertRaises(FileExistsError):
            self.build()

    def test_tampered_files(self):
        self.build()
        for changed in ("payload/capture_once.exe", "plugin.toml", "index.sig", "index.json"):
            bad = self.dir / "modified.djscopeplugin"
            with ZipFile(self.path) as src, ZipFile(bad, "w") as out:
                for name in src.namelist():
                    data = src.read(name)
                    out.writestr(name, data if name != changed else data[:-1] + bytes([data[-1] ^ 1]))
            with self.assertRaises((ValueError, sdk.InvalidSignature)):
                sdk.verify(bad)

    def test_manifest_and_paths(self):
        for name in ("../payload", "payload/NUL.exe", "/root", "payload/a.", "a\\b", "payload//bin"):
            with self.assertRaises(ValueError):
                sdk.valid_path(name)
        for old, new in [(b"com.example", b"com.djlab"), (b"frame.capture", b"bad.capability"),
                         (b"1.0.0", b"1.0.01"), (b"capture_once.exe", b"missing.exe")]:
            with self.assertRaises(ValueError):
                sdk.build(self.body.replace(old, new), self.payload, "windows-x86_64", self.key, self.path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
