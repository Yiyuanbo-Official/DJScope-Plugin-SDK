# Developing a DJScope 1.0.0 plugin

[Home](../../README.md) · [简体中文](../zh-CN/STANDARD.md)

## Lifecycle

| Stage | Plugin behavior |
|---|---|
| Install | Ship a signed package containing a native entry point and dependencies. DJScope displays manifest details for review before committing the registration. |
| Discover | Discovery reads the manifest and checks the entry point without starting the process. |
| Open | DJScope creates a session directory, starts the executable and sends hello. Reply with ready, then wait for activate. |
| Reopen | An active process may receive multiple activate messages. Focus your window or coalesce overlapping work. |
| Disable or exit | Stop outstanding work and handle closing or EOF. A new session requires a new handshake. Files and IDs from the previous session expire. |
| Upgrade | Close the running plugin. Keep the ID and signing key and increment the SemVer version. |
| Uninstall | DJScope removes managed packages and their registration. Document how users can remove or keep any data your plugin creates elsewhere. |

## Manifest

Place `plugin.toml` at the root of the package. The [capture](../../manifests/capture_once.toml) and [LUT](../../manifests/identity_lut.toml) manifests target Windows. The demo command adjusts the executable suffix on macOS. The pack command expects a platform-specific manifest.

```toml
id = "org.example.frame-info"
app_version = "1.0.0"
protocol_major = 1
publisher = "Example Studio"
entry = "bin/frame-info.exe"
actions = ["open"]
capabilities = ["frame.capture", "asset.received"]

[labels]
"zh-CN" = "帧信息"
"en-US" = "Frame info"

[descriptions]
"zh-CN" = "读取当前输入的一帧并显示格式。"
"en-US" = "Read a single frame and show its format."
```

| Field | Rules |
|---|---|
| id | Choose a stable reverse-domain ID with at least two nonempty components. Use lowercase ASCII letters, digits, hyphens and dots. Registration allows 128 bytes, but managed packages also enforce a 100-byte path component limit. Built-in IDs and the `com.djlab.` prefix are reserved. |
| app_version | Plugin SemVer. Changing only `+build` metadata does not qualify as an upgrade. |
| protocol_major | Integer 1. |
| publisher | Required for packages. Use a nonempty name. The publisher and each label may contain up to 256 UTF-8 bytes. Avoid control and bidirectional formatting characters. |
| entry | Relative to `payload/`. An entry of `bin/frame-info.exe` refers to `payload/bin/frame-info.exe`. Do not depend on the working directory. Windows requires an EXE. Use a native executable on macOS. |
| actions | DJScope requires open. The SDK packager accepts only `["open"]` for third-party tools. |
| capabilities | Required string array. Request only the capabilities you use. An empty array is valid. See the [API reference](API.md). |
| labels, descriptions | Optional localized strings. Each field falls back from exact locale to base language, then en-US and en. The ID can appear if a label is missing. |

Write UTF-8 TOML without a BOM and keep it below 32 KiB, allowing room for DJScope to rewrite the entry path. Unknown fields and capabilities fail validation. Supported interface locales are zh-CN, en-US, ja-JP, ko-KR and es-ES.

## Independent installers and external inputs

Use `.djscopeplugin` for ordinary tools. When integrating multiple host applications, your own installer must handle each installation, privileges, rollback and removal. DJScope does not run embedded installation scripts.

For manual registration, install binaries and dependencies under `tools/<id>/` first. Atomically publish `tools/<id>.toml` last. In this layout, entry is relative to `tools/`, for example `org.example.frame-info/frame-info.exe`. Adapt the package manifest before registering it manually.

- Windows uses `%APPDATA%\DJScope Native\tools`.
- macOS uses `~/Library/Application Support/DJScope Native/tools`.

A valid registration next to the host executable takes precedence for the same ID. Portable and independently registered tools have separate ownership. Removing their registration does not uninstall their binaries. Leave managed installation directories and ownership files untouched.

Resolve monitoring requires its dedicated DJScope registration, an enabled plugin and the OFX component. Installing an OFX bundle alone or declaring an arbitrary action cannot register a new input type. Third-party tools cannot reuse reserved IDs, the private calibration workflow or dedicated OFX registration. Live URL resolvers compile into the host. MCP uses a separate interface. This protocol does not use JSON-RPC.

## Runtime and privacy

Plugins run with the current user's privileges. Capability negotiation controls host operations and provides no sandbox for file or network access. Never request DJScope credentials. Explain storage, external transfers and retention before handling user media and obtain appropriate authorization. Keep private paths, credentials, raw frames and sensitive business data out of logs. Store persistent plugin data outside the installation and session directories.
