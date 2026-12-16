# Quick start

[Home](../../README.md) · [简体中文](../zh-CN/QUICKSTART.md)

## Build your first plugin

The examples use Rust and the packaging tools use Python. You can implement the [wire protocol](API.md) in any language that can ship a native executable. End users only need DJScope and your packaged plugin.

Install rustup, Python 3.11 or later, and the native build tools for your platform. Windows requires the MSVC C++ tools and Windows SDK. Apple Silicon Macs require the Xcode Command Line Tools. This repository pins Rust 1.96.1. The first build downloads dependencies.

Run one of the following command sequences from the repository root.

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools/plugin.py demo
.\.venv\Scripts\python.exe tools/test_sdk.py
```

**macOS**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python tools/plugin.py demo
.venv/bin/python tools/test_sdk.py
```

The demo command creates two signed `.djscopeplugin` files in `dist/` and prints their shared public key fingerprint. It discards the temporary private key on exit. For another build, use `demo --out dist/second-run` and uninstall the previous demo before installing the new one. For production upgrades, [create a persistent signing key](PACKAGING.md) before your first release.

## Try the examples

1. Open a small test PNG in DJScope with an active session that permits interaction. Under **Plugins → Plugin Manager → Install Plugin**, select the capture demo. Check its ID, version, capabilities and key fingerprint against the terminal output. Confirm installation and enable it if needed.
2. Select **Frame receipt demo** in Plugins. It runs without a window. Check the JSON receipt and its modification time. Each activation replaces the previous receipt.
3. Install **Apply identity LUT demo** separately. Use test footage because this operation may replace an existing LUT. An identity transform can leave the picture visually unchanged. A successful receipt contains `result_id`.
4. Disable and uninstall the demos in Plugin Manager. The examples do not save input frames or access the network. You can delete the temporary receipts manually.

| Example | Windows receipt | macOS receipt |
|---|---|---|
| [Frame receipt](../../src/bin/capture_once.rs) | `%TEMP%\djscope-capture-once.json` | `$TMPDIR/djscope-capture-once.json` |
| [Identity LUT](../../src/bin/identity_lut.rs) | `%TEMP%\djscope-identity-lut.json` | `$TMPDIR/djscope-identity-lut.json` |

```powershell
Get-Content (Join-Path $env:TEMP 'djscope-capture-once.json')
Get-Content (Join-Path $env:TEMP 'djscope-identity-lut.json')
```

## How the plugin talks to DJScope

```mermaid
sequenceDiagram
    participant D as DJScope
    participant P as Plugin
    D->>P: hello
    P->>D: ready
    D->>P: activate
    P->>D: capture
    D->>P: captured
    P->>D: received
    opt 3D LUT
        P->>D: apply
        D->>P: applied
    end
```

## Adapt the examples

Start with the [session loop](../../src/bin/common/mod.rs) and [Rust API](../../src/lib.rs). Change the ID in both your manifest and your executable, and choose your own receipt filename. To process an image, replace `io::sink()` with a temporary file you control. Only consume its contents after `copy_frame` succeeds. To send a custom LUT, replace the identity cube and declare the actual output color encoding.

Protocol v1 supports single-frame capture, LUT application, selected workspace actions, localization and shutdown. Custom panels, new live resolvers, arbitrary input drivers and MCP tool registration are outside the public API. See the [development guide](STANDARD.md) for Resolve OFX integration boundaries.
