# DJScope Plugin SDK

为 DJScope 1.0.0 编写独立桌面插件。通过插件菜单启动本机程序，用标准输入输出交换消息，在会话目录交接原始帧和 3D LUT。示例使用 Rust，打包工具使用 Python。其他语言可以直接实现 [v1 协议](docs/API.zh-CN.md)。

[开发规范](docs/STANDARD.zh-CN.md) · [API 参考](docs/API.zh-CN.md) · [签名与发布](docs/PACKAGING.zh-CN.md) · [验证记录](docs/VERIFICATION.zh-CN.md) · [JSON Schema](schemas/djscope-external-tool-v1.json)

## 第一次运行

使用 Windows x64 或 Apple Silicon Mac，安装 Rustup、对应平台的本地编译工具和 Python 3.11+。Windows 需 MSVC C++ 工具和 Windows SDK，Mac 需 Xcode 命令行工具。仓库指定 Rust 1.96.1。首次构建需要联网下载依赖。已实测 Windows x64，Mac 仅提供适配逻辑和验收步骤。

在仓库根目录运行，任选一组命令。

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

`demo` 会构建两个原生程序，在 `dist/` 写入两个 `.djscopeplugin`，并打印签名公钥指纹。两个包共用一次性测试密钥，进程结束后不保留私钥。输出目录已有同名包时可加 `--out dist/second-run`。用新密钥重新生成后，先卸载旧示例再安装。开发自己的产品请使用[持久签名密钥](docs/PACKAGING.zh-CN.md)。

## 在 DJScope 中观察结果

1. 用可操作的 DJScope 打开一张小型 PNG 测试图。进入「插件 → 插件管理 → 安装插件」，选择取帧示例包，核对 ID、版本、权限和终端打印的公钥指纹，确认安装。若处于停用状态，手动启用。
2. 从「插件」菜单点击「取帧校验示例」。示例没有独立窗口，结果写入系统临时目录。再次点击会覆盖上一次回执。若文件已存在，注意核对修改时间。
3. 单独安装「应用恒等 LUT 示例」，只在测试素材上点击。它会向当前输入应用 LUT，可能替换已有 LUT。恒等 LUT 保持数值不变，成功时回执有 `result_id`，画面不一定出现明显变化。
4. 回到插件管理停用并卸载。示例只写 JSON 回执，未保存原始素材，也不会联网。回执由示例管理，可手动删除。

| 示例 | Windows 回执 | macOS 回执 |
|---|---|---|
| [取帧](src/bin/capture_once.rs) | `%TEMP%\djscope-capture-once.json` | `$TMPDIR/djscope-capture-once.json` |
| [应用恒等 LUT](src/bin/identity_lut.rs) | `%TEMP%\djscope-identity-lut.json` | `$TMPDIR/djscope-identity-lut.json` |

```powershell
Get-Content (Join-Path $env:TEMP 'djscope-capture-once.json')
Get-Content (Join-Path $env:TEMP 'djscope-identity-lut.json')
```

## 从示例开始开发

- 先读[会话循环](src/bin/common/mod.rs)，再读 [Rust 消息类型和文件校验](src/lib.rs)。将示例清单与程序中的 ID 一起换成自己的反向域名 ID。自定义 ID 要同时调整回执文件名策略。
- 读取帧时，把 `copy_frame` 的 `io::sink()` 换成插件自有的临时文件，校验成功后再处理和回执。要传回自定义 LUT，替换 `identity_lut.rs` 中的示例数据并正确声明输出颜色含义。
- 用其他语言开发时，只需要交付能被宿主直接启动的入口和依赖。对照[握手及消息样例](docs/API.zh-CN.md)实现协议，用 [Python 打包工具](tools/plugin.py) 生成插件。用户不需要安装本 SDK。
- v1 公开能力覆盖按需取帧、应用 LUT、有限工作区操作、语言和关闭通知。暂不支持自定义分析面板、动态直播解析器、任意实时输入或新增 MCP 工具。Resolve OFX 的专用接入见[开发规范](docs/STANDARD.zh-CN.md)。

## 兼容性与授权

主程序版本、插件版本和协议主版本分别维护。本项目针对 DJScope 1.0.0 / 外部工具协议 v1。验证范围和未覆盖项见[测试记录](docs/VERIFICATION.zh-CN.md)。

本仓库中的 SDK、示例代码、打包工具、协议定义和文档采用 [MIT 许可证](LICENSE)。允许商用、修改和再分发。分发本软件的副本或实质性部分时，请保留版权声明和许可声明。

DJScope 主程序及服务不在本仓库的授权范围内。第三方依赖各自遵循原许可证。
