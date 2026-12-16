"""DJScope 1.0 plugin package builder. Never runs a packaged entry."""
import argparse
import base64
import getpass
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import tempfile
import tomllib
from zipfile import ZipFile, ZIP_DEFLATED, BadZipFile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization as pem
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ("windows-x86_64", "macos-aarch64", "macos-x86_64")
LIMIT = 512 * 1024 * 1024
CAPS = json.loads((ROOT / "schemas/djscope-external-tool-v1.json").read_bytes())["x-djscope"]["manifestCapabilities"]
DEMO = ("capture_once", "identity_lut")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def valid_path(name):
    require(isinstance(name, str) and len(name) <= 180, "Invalid path length")
    for part in name.split("/"):
        require(re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,99}", part)
                and not part.endswith(".")
                and not re.fullmatch(r"CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]", part.split(".")[0], re.I),
                f"Invalid package path: {name!r}")


def manifest(body, target):
    require(len(body) <= 32768, "Manifest exceeds 32 KiB")
    m = tomllib.loads(body.decode("utf-8"))
    keys = {"id", "entry", "app_version", "protocol_major", "publisher", "actions", "capabilities"}
    require(keys <= m.keys() <= keys | {"labels", "descriptions"}, "Missing or unknown manifest field")
    valid_path(m["id"])
    require(re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", m["id"]) and not m["id"].startswith("com.djlab."),
            "Use a non-reserved reverse-domain ID")
    require(type(m["protocol_major"]) is int and m["protocol_major"] == 1, "Expected protocol_major = 1")
    version = re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?", m["app_version"])
    require(version and all(int(i) < 2**64 for i in version.groups()[:3])
            and not any(re.fullmatch("0[0-9]+", p) for p in (version[4] or "").split(".")), "Invalid SemVer")
    valid_path("payload/" + m["entry"])
    require(target in TARGETS, "Unsupported target")
    require(not target.startswith("windows") or m["entry"].lower().endswith(".exe"), "Windows entry requires .exe")
    require(m["actions"] == ["open"], "Use actions = [\"open\"] for public tools")
    caps = m["capabilities"]
    require(isinstance(caps, list) and all(c in CAPS for c in caps) and len(set(caps)) == len(caps),
            "Invalid or duplicate capability")
    for k in ("labels", "descriptions"):
        require(isinstance(m.get(k, {}), dict) and all(isinstance(v, str) for v in m.get(k, {}).values()),
                "Expected localized strings")
    require(isinstance(m["publisher"], str) and m["publisher"].strip(), "Publisher required")
    for label in [m["publisher"], *m.get("labels", {}).values()]:
        require(len(label.encode()) <= 256 and not re.search(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", label),
                "Invalid label or publisher")
    return m


def fingerprint(public):
    return hashlib.sha256(public).hexdigest()


def regular(path):
    return not path.is_symlink() and not getattr(path.lstat(), "st_file_attributes", 0) & 0x400


def build(body, payload, target, key, output):
    m = manifest(body, target)
    require(regular(payload) and payload.is_dir(), "Expected a plain payload folder")
    payload = payload.resolve()
    require(output.suffix == ".djscopeplugin" and not output.resolve().is_relative_to(payload),
            "Write a .djscopeplugin outside the payload")
    files = {}
    seen = set()
    size = len(body)
    for f in sorted(payload.rglob("*")):
        name = "payload/" + f.relative_to(payload).as_posix()
        valid_path(name)
        require(regular(f) and f.resolve().is_relative_to(payload), "Links are not allowed")
        require(name.lower() not in seen, "Case-insensitive name conflict")
        seen.add(name.lower())
        if f.is_dir():
            continue
        require(f.is_file() and f.suffix.lower() not in {".pem", ".key", ".pfx", ".p12"}, "Unexpected payload file")
        size += f.stat().st_size
        require(size <= LIMIT and len(files) < 1023, "Payload exceeds limits")
        files[name] = f
    require("payload/" + m["entry"] in files, "Missing entry")
    pub = key.public_key().public_bytes(pem.Encoding.Raw, pem.PublicFormat.Raw)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as td:
        tmp = Path(td) / output.name
        with ZipFile(tmp, "x", compression=ZIP_DEFLATED) as z:
            z.writestr("plugin.toml", body)
            hashes = {"plugin.toml": hashlib.sha256(body).hexdigest()}
            for name, f in files.items():
                digest = hashlib.sha256()
                with f.open("rb") as src, z.open(name, "w") as dst:
                    while block := src.read(65536):
                        digest.update(block)
                        dst.write(block)
                hashes[name] = digest.hexdigest()
            index = json.dumps(dict(format=1, target=target, public_key=base64.b64encode(pub).decode(),
                                    files=hashes), sort_keys=True, separators=(",", ":")).encode()
            require(len(index) <= 262144, "Index exceeds limit")
            z.writestr("index.json", index)
            z.writestr("index.sig", key.sign(index))
        verify(tmp, fingerprint(pub), target)
        # Publish the verified file atomically. Never overwrite an existing release.
        os.link(tmp, output)
    print(output, "Ed25519 SHA-256", fingerprint(pub))


def unique(items):
    require(len(dict(items)) == len(items), "Duplicate index field")
    return dict(items)


def verify(path, expected=None, target=None):
    require(path.suffix == ".djscopeplugin" and path.stat().st_size <= LIMIT, "Invalid archive")
    with ZipFile(path) as z:
        names = z.namelist()
        require(len(names) <= 1026 and len(set(n.lower() for n in names)) == len(names), "Duplicate or extra file")
        for info in z.infolist():
            valid_path(info.filename)
            require(not stat.S_ISLNK(info.external_attr >> 16) and info.compress_type in (0, 8)
                    and not info.flag_bits & 1, "Unsupported zip entry")
        require(z.getinfo("index.json").file_size <= 262144 and z.getinfo("index.sig").file_size == 64
                and z.getinfo("plugin.toml").file_size <= 32768, "Metadata size")
        raw = z.read("index.json")
        index = json.loads(raw.decode(), object_pairs_hook=unique)
        require(set(index) == {"format", "target", "public_key", "files"} and type(index["format"]) is int
                and index["format"] == 1 and isinstance(index["files"], dict), "Invalid index")
        pub = base64.b64decode(index["public_key"], validate=True)
        Ed25519PublicKey.from_public_bytes(pub).verify(z.read("index.sig"), raw)
        require(expected is None or expected.lower() == fingerprint(pub), "Publisher key mismatch")
        require(target is None or target == index["target"], "Wrong platform")
        hashes = index["files"]
        require(set(names) == set(hashes) | {"index.json", "index.sig"} and "plugin.toml" in hashes, "Bad file list")
        size = 0
        for name, digest in hashes.items():
            size += z.getinfo(name).file_size
            require(size <= LIMIT and (name == "plugin.toml" or name.startswith("payload/")), "Unexpected content")
            with z.open(name) as f:
                require(hashlib.file_digest(f, "sha256").hexdigest() == digest, "Digest mismatch: " + name)
        m = manifest(z.read("plugin.toml"), index["target"])
        require("payload/" + m["entry"] in hashes, "Missing executable")
        return {"id": m["id"], "version": m["app_version"], "target": index["target"],
                "publisher_key_sha256": fingerprint(pub), "entry": m["entry"]}


def native_target():
    machine = platform.machine().lower()
    target = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "?") + "-" + {
        "amd64": "x86_64", "arm64": "aarch64"}.get(machine, machine)
    require(target in TARGETS, "Build on a supported native machine")
    return target


def demos(bindir, output, target, key):
    for demo in DEMO:
        exe = demo + (".exe" if target.startswith("windows") else "")
        body = (ROOT / "manifests" / (demo + ".toml")).read_bytes()
        if not exe.endswith(".exe"):
            body = body.replace((demo + ".exe").encode(), demo.encode())
        m = manifest(body, target)
        with tempfile.TemporaryDirectory() as td:
            payload = Path(td)
            (payload / exe).write_bytes((bindir / exe).read_bytes())
            (payload / "LICENSE").write_bytes((ROOT / "LICENSE").read_bytes())
            filename = f"{m['id']}-{m['app_version']}-{target}.djscopeplugin"
            build(body, payload, target, key, output / filename)


def load_key(path):
    data = path.read_bytes()
    require(b"ENCRYPTED PRIVATE KEY" in data, "Use an encrypted Ed25519 PKCS#8 PEM")
    key = pem.load_pem_private_key(data, getpass.getpass("Signing password: ").encode())
    require(isinstance(key, Ed25519PrivateKey), "Expected Ed25519")
    return key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="Build both native examples")
    demo.add_argument("--out", type=Path, default=ROOT / "dist")
    demo.add_argument("--key", type=Path)
    gen = sub.add_parser("keygen")
    gen.add_argument("path", type=Path)
    pack = sub.add_parser("pack")
    for field in ("manifest", "payload", "key", "output"):
        pack.add_argument("--" + field, type=Path, required=True)
    pack.add_argument("--target", choices=TARGETS, required=True)
    check = sub.add_parser("verify")
    check.add_argument("path", type=Path)
    check.add_argument("--fingerprint")
    check.add_argument("--target", choices=TARGETS)
    args = parser.parse_args()
    if args.command == "keygen":
        require(not args.path.resolve().is_relative_to(ROOT), "Store the key outside this repository")
        pw = getpass.getpass("New password: ")
        require(pw and pw == getpass.getpass("Repeat password: "), "Passwords missing or different")
        key = Ed25519PrivateKey.generate()
        encoded = key.private_bytes(pem.Encoding.PEM, pem.PrivateFormat.PKCS8, pem.BestAvailableEncryption(pw.encode()))
        with open(args.path, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
            f.write(encoded)
        print("Ed25519 SHA-256", fingerprint(key.public_key().public_bytes(pem.Encoding.Raw, pem.PublicFormat.Raw)))
    elif args.command == "verify":
        print(json.dumps(verify(args.path, args.fingerprint, args.target), indent=2))
    elif args.command == "pack":
        require(not args.key.resolve().is_relative_to(args.payload.resolve()), "Key must be outside payload")
        build(args.manifest.read_bytes(), args.payload, args.target, load_key(args.key), args.output)
    else:
        target = native_target()
        if args.key is None:
            print("One-time demo key. Uninstall a previous test build before reinstalling.")
        key = load_key(args.key) if args.key else Ed25519PrivateKey.generate()
        subprocess.run(["cargo", "build", "--release", "--locked", "--bins", "--target-dir", "target"],
                       cwd=ROOT, check=True)
        demos(ROOT / "target/release", args.out, target, key)


if __name__ == "__main__":
    try:
        main()
    except InvalidSignature:
        sys.exit("Invalid Ed25519 signature")
    except (TypeError, KeyError, ValueError, OSError, BadZipFile, subprocess.CalledProcessError) as e:
        sys.exit(f"Package failed: {e}")
