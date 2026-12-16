# 插件开发规范 · DJScope 1.0.0

[中文首页](../../README.zh-CN.md) · [English](../en-US/STANDARD.md)

## 生命周期

| 阶段 | 开发者要做的事 |
|---|---|
| 安装 | 用签名包交付当前平台的原生入口和运行依赖。安装前展示的信息来自清单，用户确认后才提交登记。 |
| 发现 | 宿主读取清单和入口信息。发现插件不会运行程序。不要依赖启动时自动执行。 |
| 打开 | 宿主创建独立会话目录，启动入口，发送 hello。插件在 ready 后等待 activate。 |
| 再次点击 | 活跃进程可能收到多个 activate。窗口型插件应聚焦现有窗口，任务型插件应避免重复提交。 |
| 停用或退出 | 停止工作，响应 closing 或处理 EOF，及时退出。下次启动重新握手，旧会话的文件和 ID 均失效。 |
| 升级 | 先结束运行中的插件，用同 ID、同一密钥、更高 SemVer 版本的包升级。 |
| 卸载 | 宿主移除托管包和登记。插件自有数据由开发者说明保留或清理方式。 |

## 清单

安装包根目录放 `plugin.toml`。源码示例为 [capture_once.toml](../../manifests/capture_once.toml) 和 [identity_lut.toml](../../manifests/identity_lut.toml)。示例以 Windows 为模板，`demo` 命令在 macOS 打包时自动处理入口后缀。自行使用 `pack` 时请提供目标平台的真实清单。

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

| 字段 | 约定 |
|---|---|
| id | 固定不随版本变化。使用小写 ASCII 字母、数字、连字符和点，至少两个非空段。通用登记上限 128 字节，托管包还受单段路径 100 字节限制。禁止使用 `com.djlab.` 前缀和内置 ID。 |
| app_version | 插件自身 SemVer。只改 `+build` 元数据不能升级。 |
| protocol_major | 整数 1。 |
| publisher | 签名包必填，显示名称非空。与 labels 中每个值均不超过 256 个 UTF-8 字节，避免控制字符和双向文本控制符。 |
| entry | 相对于包内 `payload/`。例如 `bin/frame-info.exe` 对应 `payload/bin/frame-info.exe`。不加 payload 前缀，不依赖当前工作目录。Windows 使用 .exe，Mac 使用原生可执行文件。 |
| actions | 宿主要求包含 open。本 SDK 为第三方工具只生成和接受 `["open"]`。 |
| capabilities | 必填字符串数组。只声明需要的能力，可为空。能力名称、握手要求和依赖关系见 [API](API.md)。 |
| labels、descriptions | 可选的语言标签到文字的映射。完整标签 → 主语言 → en-US → en，名称与说明分别回退。缺少名称时可能显示 ID。 |

使用 UTF-8 无 BOM 的 TOML，最大 32 KiB。宿主在安装时会重写 entry，为路径增长留出空间。未知字段、未知能力会导致校验失败。五种界面语言为 zh-CN、en-US、ja-JP、ko-KR、es-ES。

## 独立安装器和外部输入

常规插件优先使用 `.djscopeplugin`。若需同时安装其他宿主组件，由开发者的独立安装器负责每个产品的安装、权限、失败回滚与卸载。DJScope 不会执行包内的安装脚本。

手工登记时，先写入 `tools/<id>/` 的程序和依赖，最后原子写入 `tools/<id>.toml`。此时 entry 相对于 `tools/`，例如 `org.example.frame-info/frame-info.exe`。请勿把包内的 plugin.toml 原样复制到 tools。用户目录如下。

- Windows 为 `%APPDATA%\DJScope Native\tools`
- macOS 为 `~/Library/Application Support/DJScope Native/tools`

同 ID 时，宿主程序旁 tools 中的有效登记优先。便携登记和外部安装器登记与托管包分开管理。移除外部登记不会自动删除外部程序。不要自行修改宿主生成的隐藏安装目录或所有权文件。

Resolve 监看是专用集成，需要对应的 DJScope 注册、启用状态和 OFX 组件。单独安装 OFX 或随意声明 action 都无法注册新的输入类型。第三方插件不可借用保留 ID、校色工作流或专用 OFX 注册。直播地址解析器随宿主编译。MCP 使用单独接口，插件 stdio 不接受 JSON-RPC。

## 运行与隐私

插件在当前用户权限下运行。能力协商限制宿主配合执行的操作，不能隔离插件自己的文件或网络访问。不要向用户索取 DJScope 登录凭据。对素材落盘、外发和长期保留要向用户说明并取得相应授权。不要记录原始帧、私人路径、会话凭据或未脱敏的业务信息。插件应自行管理持久数据，不能写入安装目录或依赖会话目录长期存在。
