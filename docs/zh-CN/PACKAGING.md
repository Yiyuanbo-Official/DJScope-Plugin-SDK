# 签名、打包和升级

[中文首页](../../README.zh-CN.md) · [English](../en-US/PACKAGING.md)

使用 Python 3.11+ 和 [requirements.txt](../../requirements.txt)。下文的 `python` 指安装了依赖的虚拟环境解释器。Windows 可以直接使用 `.\.venv\Scripts\python.exe`，macOS 使用 `.venv/bin/python`。

## 一次性演示

```bash
python tools/plugin.py demo
python tools/test_sdk.py
```

两个演示包共用一把临时 Ed25519 密钥，私钥只存在于该次进程内。重新打包会变更指纹。需要长期升级的插件，请从第一次发布起使用稳定密钥。工具会拒绝覆盖已有文件，换输出位置可用 `--out dist/another-run`。

## 给自己的插件打包

以 Windows 为例。项目外设置一个只有自己能访问的私钥路径。运行时会提示输入密码。私钥采用加密 PKCS#8 PEM，密码应独立保管。丢失私钥将无法按相同签名升级。

```powershell
$python = '.\.venv\Scripts\python.exe'
$key = Join-Path $HOME 'frame-info-signing.pem'
& $python tools/plugin.py keygen $key
```

私钥只创建一次。项目中按以下结构准备真实可执行程序和[示例清单](STANDARD.md)。确保清单里的 ID、协议版本、能力列表与程序实际握手一致。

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

在 macOS 原生终端，先确保入口已针对实际架构编译，将 `entry` 改成 `bin/frame-info`。使用相同的插件签名身份时，应通过自己的安全密钥管理流程提供对应私钥。

```bash
.venv/bin/python tools/plugin.py pack --manifest my-plugin/plugin.toml --payload my-plugin/payload --target macos-aarch64 --key "$HOME/frame-info-signing.pem" --output dist/org.example.frame-info-1.0.0-macos-aarch64.djscopeplugin
```

支持的包标记有 `windows-x86_64`、`macos-aarch64`、`macos-x86_64`。最后一项只是协议标记，本项目未验证 Intel Mac。目标须匹配宿主进程架构。打包不会交叉编译，verify 也不会运行入口或检查全部动态库。示例工具生成原子输出使用硬链接，请在支持硬链接的本地文件系统上打包。

## 包格式 v1

```text
<name>.djscopeplugin                 ZIP 容器
├── plugin.toml                     UTF-8 清单
├── payload/                        入口和依赖
├── index.json                      UTF-8 索引
└── index.sig                       64 字节 Ed25519 签名
```

- `index.json` 只含 `format`（整数 1）、`target`、`public_key`（32 字节原始 Ed25519 公钥的标准 Base64）和 `files`。files 将 plugin.toml 与 payload 下的每个文件路径映射到小写 SHA-256 十六进制摘要。index.json 与 index.sig 不列入 files。
- `index.sig` 对 index.json 原始字节直接签名。签名后不能重新排版或重新编码索引。禁止额外文件、显式目录项、符号链接、绝对路径、反斜杠、大小写冲突和穿越路径。工具使用 Deflate 压缩。
- ZIP 文件最大 512 MiB。索引列出的所有文件解压后合计最大 512 MiB，最多 1,024 个，含清单。索引最大 256 KiB。清单最大 32 KiB。
- 包内路径最大 180 字节，每段最大 100 字节，只使用 ASCII 字母、数字、点、下划线和连字符。SDK 还拒绝以点开头或结尾的段、Windows 保留设备名、部分密钥文件扩展名及重复能力。只把需要交付的文件放入 payload，勿将仓库根目录作为 payload。

## 信任与升级

1. 首次分发时，通过可信渠道公布公钥指纹。指纹是 **32 字节原始公钥的 SHA-256**，与整个包的 SHA-256 不同。只检查包内自带公钥不能确认作者身份。用 `python tools/plugin.py verify 包路径 --fingerprint 预先保存的64位指纹` 可同时核验预期密钥。
2. 插件签名与 DJScope 主程序更新签名分开管理，不能使用主程序签名密钥。操作系统要求的开发者签名和公证也要独立处理。
3. 升级时修改 app_version，重新编译、签名并验证。安装同版本、降级、换钥、同 ID 的便携登记或正在运行的旧实例都可能被拒绝。先关闭插件或停用，再重试。
4. 只发布可安装包、版本说明和必要的校验信息。不要提交私钥、密码、用户素材、回执、构建缓存或主程序源码。示例构建命令会自动将 SDK 的 LICENSE 放入示例包。自行使用 pack 分发包含 SDK 实质性部分的插件时，请将 LICENSE 放入 payload，并检查第三方依赖的许可。

## 常见问题

| 现象 | 先检查 |
|---|---|
| 找不到安装入口 | 当前是否只读、授权是否可用，是否在插件管理窗口 |
| 提示包无效 | 执行 verify，核对入口相对路径、清单大小、ZIP 完整性、平台和签名 |
| 已安装但打不开 | 检查启用状态、同 ID 登记、程序架构、动态库、标准输出污染、12 秒握手超时 |
| 取帧无结果 | 打开已成功显示的输入，查看 JSON 修改时间和 error 字段。确认收到 activate 后才发 capture |
| 没看到画面变化 | 恒等 LUT 数值不变，先查 result_id，再到宿主检查 LUT 状态 |
| 只在某一语言显示异常 | 检查 labels 和 descriptions 的语言标记，独立窗口也要处理 locale 消息 |
| 第二次构建报文件已存在 | 使用新的 --out 目录。升级还需保留原密钥并提高版本 |
