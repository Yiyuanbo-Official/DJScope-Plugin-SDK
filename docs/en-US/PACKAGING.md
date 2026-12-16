# Signing, packaging and upgrades

[Home](../../README.md) · [简体中文](../zh-CN/PACKAGING.md)

Use Python 3.11+ with [the required packages](../../requirements.txt). Run commands from the repository root. For `python` use your virtual environment interpreter, `.\.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on macOS.

## Disposable demo builds

```bash
python tools/plugin.py demo
python tools/test_sdk.py
```

The two demos share one ephemeral Ed25519 key per invocation. Subsequent builds have different fingerprints. Start production releases with a persistent key. Existing output files are protected against replacement. Use `--out dist/another-run` to select a different demo output directory.

## Package your own executable

Choose a private location outside the project. The command prompts for a password and writes an encrypted PKCS#8 PEM. Back up the password and key separately. Losing the signing key prevents future same-key upgrades.

```powershell
$python = '.\.venv\Scripts\python.exe'
$key = Join-Path $HOME 'frame-info-signing.pem'
& $python tools/plugin.py keygen $key
```

Generate the key once. Prepare a [manifest](STANDARD.md) and your native files as shown below. Check that the ID, protocol version and capabilities match your handshake.

```text
my-plugin/
├── plugin.toml
└── payload/
    └── bin/
        └── frame-info.exe
```

```powershell
$out = 'dist/org.example.frame-info-1.0.0-windows-x86_64.djscopeplugin'
& $python tools/plugin.py pack --manifest my-plugin/plugin.toml --payload my-plugin/payload --target windows-x86_64 --key $key --output $out
& $python tools/plugin.py verify $out --target windows-x86_64
Get-FileHash -Algorithm SHA256 -LiteralPath $out
```

For Apple Silicon, build a native executable and change entry to `bin/frame-info`. Use a secure key management process to make the appropriate signing identity available on the build machine.

```bash
.venv/bin/python tools/plugin.py pack --manifest my-plugin/plugin.toml --payload my-plugin/payload --target macos-aarch64 --key "$HOME/frame-info-signing.pem" --output dist/org.example.frame-info-1.0.0-macos-aarch64.djscopeplugin
```

Target identifiers are `windows-x86_64`, `macos-aarch64` and `macos-x86_64`. Intel Mac is an accepted identifier only and has not been tested here. Match the host process architecture. Packaging does not cross-compile. Verification checks package contents without launching the entry or loading its libraries. Use an output filesystem that supports hard links for atomic publication.

## Package format v1

```text
<name>.djscopeplugin       ZIP container
├── plugin.toml           UTF-8 manifest
├── payload/              executable and dependencies
├── index.json            UTF-8 index
└── index.sig             64-byte Ed25519 signature
```

- The only index fields are `format` (integer 1), `target`, `public_key` (standard Base64 of the 32-byte raw Ed25519 public key) and `files`. Map plugin.toml and each payload file to its lowercase hexadecimal SHA-256 digest. Exclude both index files from the map.
- Sign the original index.json bytes directly. Do not reformat or re-encode after signing. Omit extra files, explicit directory entries, links, absolute paths, backslashes, case collisions and parent traversal. The SDK uses Deflate compression.
- The ZIP and the total uncompressed indexed data each have a 512 MiB limit. Index up to 1,024 files including the manifest. The index limit is 256 KiB and the manifest limit is 32 KiB.
- Limit paths to 180 ASCII bytes and components to 100 bytes. Use letters, digits, dots, underscores and hyphens. The SDK rejects leading or trailing dots, reserved Windows device names, common private key file extensions and duplicate capabilities. Stage only intended deliverables in payload.

## Publisher trust

1. Publish the SHA-256 fingerprint of the **raw 32-byte public key** via a trusted channel. The package digest covers a different object. The embedded key alone cannot authenticate an author's identity. Run `python tools/plugin.py verify PACKAGE --fingerprint EXPECTED_HEX` with the previously trusted 64-digit fingerprint.
2. Use a dedicated plugin key. DJScope application update keys and platform code signing or notarization are separate concerns.
3. For upgrades, bump app_version, rebuild, sign and verify. Same-version builds, downgrades, key changes, portable collisions and active sessions can block installation. Stop the previous session before retrying.
4. Distribute the package, release notes and checksums. Keep private keys, credentials, user media, receipts, build caches and host sources out of the repository. The demo builder includes the SDK LICENSE. When distributing substantial SDK code via pack, include LICENSE in payload and check third-party notices.

## Troubleshooting

| Symptom | What to check |
|---|---|
| Install unavailable | Open Plugin Manager with a valid, interactive session. |
| Invalid package | Run verify and inspect paths, manifest size, ZIP integrity, target and signature. |
| Installed but will not launch | Check enablement, duplicate IDs, architecture, libraries, stdout contamination and the 12-second handshake limit. |
| No receipt | Load a visible input, check receipt modification time and error field, and wait for activate before capture. |
| Picture unchanged | An identity LUT preserves values. Check result_id and the host LUT state. |
| Translation missing | Verify label and description tags and process locale messages in the plugin window. |
| Output exists | Choose another --out directory. Keep the signing key and increment the version for upgrades. |
