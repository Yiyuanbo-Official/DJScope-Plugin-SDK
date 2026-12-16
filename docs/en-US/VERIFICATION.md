# SDK verification report

[Home](../../README.md) · [简体中文](../zh-CN/VERIFICATION.md)

The original Windows x64 validation ran on 2026-12-15 with DJScope 1.0.0, protocol v1, Rust 1.96.1, Python 3.12.0 and cryptography 45.0.6.

## Reproduce the public tests

Follow the [README](../../README.md) to install dependencies. Use an unused output directory.

```bash
cargo fmt --all -- --check
cargo clippy --locked --all-targets -- -D warnings
python tools/plugin.py demo --out dist/check-1
python tools/test_sdk.py
```

Expect `Ran 10 tests` and `OK`. Python starts the real demo processes and simulates the host with temporary fixtures. The tests cover frame transfer, activation coalescing, locale switching, shutdown, EOF, broken or oversized messages, retries, checksum failures, LUT transfer, encrypted keys, signature verification, tampering, platform checks and paths. These checks do not install anything in the user's DJScope profile.

## Host-side evidence

| Check | Result and scope |
|---|---|
| Contract | Regenerated from the 1.0.0 Rust types. The public schema excludes private calibration messages and definitions. It contains eight host and ten plugin messages. All 16 API sample messages passed schema validation. |
| Independent build | Both Windows x64 binaries compiled in Release mode. Formatting and Clippy passed. |
| Interoperability | The capture demo passed cross-language tests for valid and invalid handshakes, acknowledgments, retries, localization and shutdown. |
| Installation | Five host package tests passed, including discovery, binary digest checks, removal, version rules, locked files and malformed packages. The built-in SDK package test used the capture example. |
| Two Windows packages | An isolated harness used host code for verification, installation, removal, manifests and messages. Both demos passed installation, duplicate version rejection, discovery, launch, handshake, activation, PNG transfer, acknowledgment, shutdown and removal. The host 3D LUT parser accepted the identity cube. The harness supplied a synthetic 1×1 PNG and simulated the applied response. |

Host tests require internal development code. The ten public tests run independently. Real desktop UI interaction, GPU display results and macOS installation remain unverified. Demo keys are temporary test identities.

## Target-device checklist

- [ ] Record OS, architecture, host and plugin versions, package SHA-256 and publisher fingerprint.
- [ ] Test cancellation and installation in a clean profile. Check visibility, enablement, disabling and restart behavior.
- [ ] Check the no-input error. Test PNG, paused video and live sources. Inspect receipt time, size, digest and timestamp.
- [ ] Verify the identity LUT result ID, preview and scopes. Test a nonidentity LUT with a known result and confirm that input changes cannot silently target the wrong source.
- [ ] Exercise missing libraries, cancellation, language changes, exit, same-key upgrades, key mismatch rejection and uninstall.
- [ ] On Apple Silicon verify the native build, executable permissions, dynamic libraries, signing and first launch prompts.
