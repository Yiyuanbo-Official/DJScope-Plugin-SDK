# DJScope Plugin SDK

**English** · [简体中文](README.zh-CN.md) · [Explore and download DJScope](https://www.yiyuanbo.com/software/djscope)

**DJScope** is a real-time video monitoring and analysis tool for film sets and live production. Switch between cameras to check exposure on the waveform and compare color casts and skin tones on the RGB parade and vectorscope.

[![DJScope showing the camera feed, waveform, RGB parade and vectorscope](docs/workspace.webp)](https://www.yiyuanbo.com/software/djscope)

## Using plugins

**Install a plugin.** Get a `.djscopeplugin` file for your platform from a trusted developer. Open **Plugins → Plugin Manager → Install Plugin**, check the publisher fingerprint and capabilities, then confirm. Select an input and launch the tool from **Plugins**.

**Build a plugin.** Capture a frame, analyze its colors in your own tool and send a 3D LUT back to the corresponding input in DJScope. The SDK includes two Rust examples and Python signing and packaging tools. You can implement the public protocol in other languages too.

[Quick start](docs/en-US/QUICKSTART.md) · [Frame capture example](src/bin/capture_once.rs) · [LUT example](src/bin/identity_lut.rs)

[Development guide](docs/en-US/STANDARD.md) · [API reference](docs/en-US/API.md) · [JSON Schema](schemas/djscope-external-tool-v1.json) · [Signing and distribution](docs/en-US/PACKAGING.md) · [Verification](docs/en-US/VERIFICATION.md)

DJScope 1.0.0 · Protocol v1 · Windows x64 tested · macOS validation pending

The SDK, examples, tools and developer documentation use the [MIT License](LICENSE). DJScope desktop, its services and the product screenshot are outside that license. Third-party dependencies retain their own licenses.
