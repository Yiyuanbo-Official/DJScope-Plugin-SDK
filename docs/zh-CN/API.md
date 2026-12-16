# 外部工具协议 v1 · API 参考

[中文首页](../../README.zh-CN.md) · [English](../en-US/API.md)

适用于 DJScope 1.0.0。参见 [JSON Schema](../../schemas/djscope-external-tool-v1.json)、[Rust API](../../src/lib.rs) 和[完整会话示例](../../src/bin/common/mod.rs)。本文中的宿主指 DJScope，插件指独立子进程。

## 1. 启动和帧格式

宿主按参数数组启动 `<entry> --connect-stdio <session-dir>`。路径可能包含空格和非 ASCII 字符。读取 stdin、写 stdout，均使用二进制模式。stdout 专用于协议，宿主丢弃 stderr。不要向 stdout 打印日志、欢迎语或异常栈。

每个报文为 **4 字节小端无符号整数 N，后接恰好 N 字节的 UTF-8 JSON 对象**。N 仅包含正文，范围 1 至 65,536。每条消息写完立即 flush。不要添加换行分隔符。循环读取直至读满，只有在新长度头之前遇到 EOF 才是正常结束。遇到截断、越界、无效 JSON 或握手身份不匹配应终止会话。下例展示 Python 的线格式。

```python
import json, struct

def read_exact(stream, size):
    data = bytearray()
    while len(data) < size:
        chunk = stream.read(size - len(data))
        if not chunk:
            raise EOFError("truncated message")
        data.extend(chunk)
    return bytes(data)

def receive(stream):
    first = stream.read(1)
    if not first:
        return None
    n, = struct.unpack("<I", first + read_exact(stream, 3))
    if not 1 <= n <= 65536:
        raise ValueError("message length")
    return json.loads(read_exact(stream, n).decode("utf-8"))

def send(stream, obj):
    body = json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if not 1 <= len(body) <= 65536:
        raise ValueError("message length")
    stream.write(struct.pack("<I", len(body)) + body)
    stream.flush()
```

## 2. 握手和状态

以下每行分别表示一条消息的正文，省略二进制头。顺序为宿主、插件、宿主、插件、宿主、插件。例中 3 字节文件内容为 ASCII 的 `abc`，用于演示摘要，实际业务应按 metadata 判断媒体布局。

```jsonl
{"type":"hello","protocol_major":1,"tool_id":"com.example.capture-once","capabilities":["frame.capture","asset.received","ui.locale","session.closing"],"locale":"zh-CN"}
{"type":"ready","protocol_major":1,"tool_id":"com.example.capture-once","capabilities":["frame.capture","asset.received","ui.locale","session.closing"]}
{"type":"activate"}
{"type":"capture","request_id":1}
{"type":"captured","request_id":1,"capture_id":37,"asset":{"bytes":3,"sha256":"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"},"metadata":{},"timestamp_us":250}
{"type":"received","capture_id":37}
```

- 宿主先发 hello。插件核对 `tool_id`、`protocol_major` 和必需能力，在 12 秒内回 ready。仅确认实际支持且宿主提供的能力。握手通过后，交互启动会收到 activate。再次激活可复用当前会话。
- 请求 ID 使用整数，从 1 开始递增且小于 2⁶³。一次只发一个业务请求，等待 captured、applied、completed 或 error 后再继续。近期重复 ID 可能回放缓存结果，正在处理的相同 ID 不重复执行，过旧 ID 会失败。重试前先确认业务状态，再使用新 ID。
- `request_id` 对应一次操作，`capture_id` 对应一次取帧的目标，`result_id` 是应用 LUT 后的会话结果字符串。三者不可互换。语言变更的 request_id 由宿主分配，独立于业务请求序列。使用 JavaScript 等语言时注意 64 位整数精度。
- 消息字段区分大小写。类型和枚举使用 snake_case。不要向协议消息添加未定义字段。`metadata` 是可扩展 JSON，接收方应能忽略未知字段。

## 3. 能力与消息

下表列出 v1 第三方接口的全部消息。字段列省略 `type`。布尔值为 JSON boolean，ID 和微秒为非负整数，路径为字符串。每个业务请求都可能收到 error。

| 能力 | 声明与协商 |
|---|---|
| `frame.capture` | 清单声明即为必需能力，发 capture |
| `asset.received` | 清单声明即为必需能力，收件后发 received，建议与取帧一起声明 |
| `scope.apply_lut` | 清单声明即为必需能力，允许 apply 和 apply_file 的基础操作 |
| `scope.apply_lut_file` | 清单声明且握手双方确认，apply_file 还需要 scope.apply_lut |
| `scope.workspace` | 清单声明且双方确认，允许 open_video、set_lut_enabled、apply_external_source |
| `ui.locale` | 宿主会主动提供，插件按实现选择是否在 ready 确认 |
| `session.closing` | 同上，建议支持以便有序退出 |

**宿主 → 插件**

| type | 字段 | 处理 |
|---|---|---|
| hello | protocol_major, tool_id, capabilities[], locale | 校验并回 ready |
| activate | 无 | 展示窗口或开始任务 |
| captured | request_id, capture_id, asset, metadata, timestamp_us | 校验资产后回 received |
| applied | request_id, capture_id, result_id, timestamp_us | 保存不透明的 result_id |
| completed | request_id | 操作已受理或完成，见对应命令 |
| error | request_id, code, message | 用 code 分支，message 仅作诊断 |
| locale | request_id, locale | 回 locale_result |
| closing | pending_request_id，可为 null | 取消待处理请求，尽快回 closing_ack 并退出 |

**插件 → 宿主**

| type | 字段 | 返回或用途 |
|---|---|---|
| ready | protocol_major, tool_id, capabilities[] | 仅握手一次 |
| capture | request_id | captured |
| received | capture_id | 无单独回执，宿主可立即删除帧文件 |
| apply | request_id, capture_id, asset, output | applied，读取会话内 LUT |
| apply_file | request_id, capture_id, path, output | applied，读取插件提供的本机 .cube 绝对路径 |
| open_video | request_id | completed 表示已发起视频选择，不能据此认定选择成功 |
| set_lut_enabled | request_id, result_id, enabled | completed，限本会话自己的结果 |
| apply_external_source | request_id, source, path, output | applied，指定输入和本机 LUT；不要求先 capture，当前实现的 capture_id 为 0 |
| locale_result | request_id, requested_locale, active_locale, outcome | 保留原请求 ID 与语言，outcome 为 applied 或 unsupported |
| closing_ack | 无 | 收到关闭通知后回应 |

## 4. 帧交接

`Asset` 为 `{"bytes":3,"sha256":"…"}`，使用文件实际字节数与小写 64 位十六进制 SHA-256。帧文件 `frame-<capture_id>.bin` 最大 256 MiB，LUT 文件 `lut-<request_id>.cube` 最大 32 MiB，均不能为空。只在宿主提供的会话目录内按 ID 生成文件名。拒绝链接、非常规文件、长度或摘要不匹配。校验失败不能回 received。需要保留数据时，在回执前完成自有副本校验。

当前每会话同一时刻只租借一个帧文件，约 60 秒后到期。宿主最多保留最近 32 个取帧目标，收到 received 后目标仍可被引用。输入切换、视频位置变化和资源失效可能使应用失败。不要用会话临时文件名当作持久引用。`timestamp_us` 以微秒计，时间基准依来源而定，不能当作 UTC。

| 来源 | 判定与读取 |
|---|---|
| 图片文件 | `metadata.payload.kind = original-image`，读取原始文件编码，并非固定 RGBA |
| 视频文件 | `native-video-planes`，按 payload 的 format、bitDepth、size、strides、offsets 解读。跨度和偏移单位为字节。NV12 使用 Y 和交错 UV，高位深 le 格式按小端容器读。 |
| 实时画面 | 查看 `metadata.descriptor` 的 format、codedSize、displaySize、bitDepth、planes、color。使用前逐平面检查 offsetBytes、strideBytes、rows 和 rowBytes，防止越界。 |

不能假设捕获的是应用 CST、LUT 或锁定工作空间后的屏幕截图。不要只凭扩展名推断色彩空间或位深。遇到无法识别的格式可在完成资产校验后释放文件，并在插件界面说明不支持该格式。v1 未定义长期稳定的独立媒体 Schema。

## 5. 应用 LUT

`apply` 使用与 request_id 对应的 .cube 文件。先写同目录临时文件，写完并关闭后原子发布，最后发消息。宿主读取后可能立即删除。支持 3D .cube，网格边长 2 到 65，红通道变化最快。演示程序使用 2×2×2 恒等 LUT。[完整代码](../../src/bin/identity_lut.rs)

```jsonl
{"type":"apply_file","request_id":2,"capture_id":37,"path":"C:/Example/look.cube","output":"input_color"}
{"type":"applied","request_id":2,"capture_id":37,"result_id":"tool-123-1","timestamp_us":250}
{"type":"set_lut_enabled","request_id":3,"result_id":"tool-123-1","enabled":false}
{"type":"completed","request_id":3}
```

此例需要事先声明并确认文件与工作区能力。`output` 按 LUT 实际输出填写，可选 `input_color`、`srgb`、`bt709`、`gamma22`、`bt1886`、`linear`、`pq`、`hlg`、`davinci_intermediate`。`input_color` 表示沿用输入色彩解释。枚举存在不代表宿主承诺完整 HDR 显示支持。

`apply_external_source` 的外层 path 指向本机 .cube 文件。source 有两种形式，内层 path 为输入的绝对路径。读取本机媒体或改变工作区前应让用户明确选择目标。

```jsonl
{"type":"apply_external_source","request_id":4,"source":{"kind":"video","path":"C:/Example/clip.mov","position_us":2000000},"path":"C:/Example/look.cube","output":"srgb"}
{"type":"apply_external_source","request_id":5,"source":{"kind":"image","path":"C:/Example/chart.png","sha256":"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"},"path":"C:/Example/look.cube","output":"input_color"}
```

路径、摘要与 ID 仅演示格式，运行时替换为实际值。两条请求独立演示，不能并发提交。

## 6. 语言、关闭和错误恢复

插件不支持请求的语言时保持当前语言，报告实际 active_locale。正常退出宿主时所有插件共享最长约 500 ms 的等待窗口。即使协商关闭，也需处理意外 EOF。

```jsonl
{"type":"locale","request_id":7,"locale":"ja-JP"}
{"type":"locale_result","request_id":7,"requested_locale":"ja-JP","active_locale":"zh-CN","outcome":"unsupported"}
{"type":"closing","pending_request_id":null}
{"type":"closing_ack"}
```

| 错误码 | 推荐处理 |
|---|---|
| NO_INPUT、FRAME_NOT_READY、FRAME_UNAVAILABLE、FRAME_CHANGED | 等待有效输入或可见帧，再由用户重试 |
| ASSET_PENDING | 上一个取帧文件仍在租期内，先完成校验和回执 |
| BUSY、REQUEST_TIMEOUT | 确认上一次操作状态，避免重复写入或高频轮询 |
| INVALID_REQUEST_ID、REQUEST_EXPIRED | 检查序号与会话，避免重用旧 ID |
| UNSUPPORTED_OPERATION | 检查清单与协商结果，不要盲目重试 |
| CAPTURE_EXPIRED、SOURCE_UNAVAILABLE | 确认目标文件与播放位置，重新捕获 |
| INVALID_LUT、APPLY_FAILED | 检查网格、文件长度、路径权限、会话归属和输出设置 |

未知错误码应有兜底提示。不要解析 message 中的人类语言文本来控制流程。
