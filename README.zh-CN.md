# DJScope Plugin SDK

[English](README.md) · **简体中文** · [产品介绍与下载](https://www.yiyuanbo.com/software/djscope)

**DJScope** 是面向影视拍摄和直播制作的实时画面分析与监看工具。切换不同机位时，你可以用波形图检查曝光，用 RGB 分量图和矢量示波器比较色偏与肤色。

[![DJScope 工作区，左上为输入画面，右上为波形图，下方为 RGB 分量图和矢量示波器](docs/workspace.webp)](https://www.yiyuanbo.com/software/djscope)

## 如何使用插件

**使用已有插件**　从可信开发者处获取与你的平台匹配的 `.djscopeplugin` 文件。进入「插件 → 插件管理 → 安装插件」，核对发布者指纹与权限后确认安装。选择输入，再从「插件」菜单打开它。

**开发自己的插件**　例如，你可以读取当前帧，在自己的工具中分析颜色，再将生成的 3D LUT 应用到 DJScope 中对应的输入。SDK 提供两个 Rust 示例和 Python 签名打包工具，也可以用其他语言实现公开协议。

[快速开始](docs/zh-CN/QUICKSTART.md) · [取帧示例](src/bin/capture_once.rs) · [LUT 示例](src/bin/identity_lut.rs)

[开发规范](docs/zh-CN/STANDARD.md) · [API 参考](docs/zh-CN/API.md) · [协议 Schema](schemas/djscope-external-tool-v1.json) · [签名与发布](docs/zh-CN/PACKAGING.md) · [验证记录](docs/zh-CN/VERIFICATION.md)

DJScope 1.0.0 · 协议 v1 · Windows x64 已验证 · macOS 待验证

SDK、示例、工具及开发文档采用 [MIT 许可证](LICENSE)。DJScope 主程序、服务和官网产品截图不在此授权范围内。第三方依赖遵循各自的许可证。
