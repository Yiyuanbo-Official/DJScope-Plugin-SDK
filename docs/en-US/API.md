# DJScope external tool API v1

[Home](../../README.md) · [简体中文](../zh-CN/API.md)

For DJScope 1.0.0. See the [public schema](../../schemas/djscope-external-tool-v1.json), [Rust types](../../src/lib.rs) and [complete session loop](../../src/bin/common/mod.rs). The host is DJScope and the tool is your child process.

## 1. Launch and framing

The host launches `<entry> --connect-stdio <session-dir>`. Parse the arguments individually. Paths may contain spaces or Unicode. Use binary stdin and stdout and keep stdout exclusively for the protocol. The host discards stderr.

Prefix each UTF-8 JSON object with its **four-byte unsigned little-endian byte count**. The body must be 1–65,536 bytes. Flush after every message. Do not append a newline. Read the full header and body. EOF before the next header is normal. Terminate the session on truncation, invalid lengths, invalid JSON or an identity mismatch.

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

## 2. Handshake and state

Each line below represents one JSON body without its length prefix. The host speaks first, then the two sides alternate. The digest corresponds to the three ASCII bytes `abc`. This example illustrates framing and does not contain a decodable image.

```jsonl
{"type":"hello","protocol_major":1,"tool_id":"com.example.capture-once","capabilities":["frame.capture","asset.received","ui.locale","session.closing"],"locale":"zh-CN"}
{"type":"ready","protocol_major":1,"tool_id":"com.example.capture-once","capabilities":["frame.capture","asset.received","ui.locale","session.closing"]}
{"type":"activate"}
{"type":"capture","request_id":1}
{"type":"captured","request_id":1,"capture_id":37,"asset":{"bytes":3,"sha256":"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"},"metadata":{},"timestamp_us":250}
{"type":"received","capture_id":37}
```

- Validate tool_id, protocol_major and required capabilities. Reply with ready within 12 seconds. Acknowledge only implemented capabilities offered in hello. Interactive launches send activate after the handshake. Later activations can reuse the process.
- Start request_id at 1 and increase it monotonically within the session. Keep it below 2⁶³. Wait for captured, applied, completed or error before another business request. Recent duplicates may replay cached results. Pending duplicates do not repeat the work. Expired IDs fail. Check the operation status before retrying with a new ID.
- request_id identifies an operation, capture_id identifies a captured target and result_id is an opaque session-specific LUT result. The host allocates locale request IDs independently. Preserve integer precision in languages such as JavaScript.
- Message fields are case sensitive. Type and enum names use snake_case. Do not add undeclared fields. Metadata is extensible JSON. Ignore unfamiliar metadata fields.

## 3. Capabilities and messages

| Capability | Contract |
|---|---|
| `frame.capture` | Required when declared. Enables capture. |
| `asset.received` | Required when declared. Pair with capture to acknowledge a frame. |
| `scope.apply_lut` | Required when declared. Enables apply and is a prerequisite for apply_file. |
| `scope.apply_lut_file` | Declare in the manifest and negotiate in ready. Requires scope.apply_lut for apply_file. |
| `scope.workspace` | Declare and negotiate to use open_video, set_lut_enabled or apply_external_source. |
| `ui.locale` | Offered at runtime. Confirm if supported. |
| `session.closing` | Offered at runtime. Confirm to receive graceful shutdown notifications. |

Every message includes type. IDs other than result_id and timestamps in microseconds use nonnegative integers. Paths are strings. Each business request can fail with error.

### Host → plugin

| type | Fields | Handling |
|---|---|---|
| hello | protocol_major, tool_id, capabilities[], locale | Validate and reply with ready |
| activate | none | Focus the window or start work |
| captured | request_id, capture_id, asset, metadata, timestamp_us | Verify the asset and send received |
| applied | request_id, capture_id, result_id, timestamp_us | Save the opaque result ID |
| completed | request_id | Operation accepted or completed as described below |
| error | request_id, code, message | Branch on code. Use message for diagnosis |
| locale | request_id, locale | Reply with locale_result |
| closing | pending_request_id, possibly null | Cancel work, send closing_ack promptly and exit |

### Plugin → host

| type | Fields | Result |
|---|---|---|
| ready | protocol_major, tool_id, capabilities[] | Handshake once |
| capture | request_id | captured |
| received | capture_id | No reply. The host can delete the file immediately |
| apply | request_id, capture_id, asset, output | applied, using a session LUT |
| apply_file | request_id, capture_id, path, output | applied, using an absolute local .cube path |
| open_video | request_id | completed means selection was requested. The user may still cancel |
| set_lut_enabled | request_id, result_id, enabled | completed, boolean toggle for a result owned by this session |
| apply_external_source | request_id, source, path, output | applied, using a specified source and local LUT. No preceding capture required. Current capture_id is 0 |
| locale_result | request_id, requested_locale, active_locale, outcome | Echo request ID and requested locale. Report applied or unsupported |
| closing_ack | none | Acknowledge shutdown |

## 4. Frame handoff

An asset contains `bytes` and `sha256`, the exact byte count and 64 lowercase hexadecimal digest characters. Session files are `frame-<capture_id>.bin` up to 256 MiB and `lut-<request_id>.cube` up to 32 MiB. Reject empty files, links, nonregular files, size mismatches and checksum failures. Construct names from IDs inside the session directory only. If verification fails, do not acknowledge. Finish verifying any private copy before sending received.

One outstanding frame file is allowed per session. Its lease lasts about 60 seconds. The host remembers up to 32 recent capture targets. Acknowledgment releases the file while the target can remain valid. Input switches, changed video positions or expired resources can cause application to fail. Never persist a temporary session path. The timestamp_us time base depends on the source and cannot be assumed to be UTC.

| Input | Interpretation |
|---|---|
| Image | `metadata.payload.kind = original-image`. Decode the original file format. |
| Video | `native-video-planes`. Read format, bitDepth, size, strides and offsets in payload. Strides and offsets use bytes. NV12 has Y and interleaved UV. High-depth le formats use little-endian containers. |
| Live input | Inspect format, codedSize, displaySize, bitDepth, planes and color in `metadata.descriptor`. Check offsetBytes, strideBytes, rows and rowBytes for every plane before reading. |

The frame may precede preview CST, LUT and workspace conversions. Do not infer encoding or bit depth from filenames. For an unsupported format, verify and release the asset and report the limitation in your own UI. Protocol v1 does not guarantee a stable media metadata schema.

## 5. Applying a LUT

For apply, write a temporary file in the session directory, flush and close it, then atomically publish it under the request-specific name. Send the message only after publication. The host can remove the file after reading it. The 3D .cube grid supports 2–65 samples per axis with red changing fastest. See the [2×2×2 identity example](../../src/bin/identity_lut.rs).

```jsonl
{"type":"apply_file","request_id":2,"capture_id":37,"path":"C:/Example/look.cube","output":"input_color"}
{"type":"applied","request_id":2,"capture_id":37,"result_id":"tool-123-1","timestamp_us":250}
{"type":"set_lut_enabled","request_id":3,"result_id":"tool-123-1","enabled":false}
{"type":"completed","request_id":3}
```

Negotiate file and workspace access before using these operations. Choose output to match the actual encoding. Values are `input_color`, `srgb`, `bt709`, `gamma22`, `bt1886`, `linear`, `pq`, `hlg` and `davinci_intermediate`. input_color retains the input interpretation. The enum alone does not imply full HDR display support.

For apply_external_source the outer path identifies the local .cube and the nested path is the absolute input path. Ask the user to choose the target before reading media or changing the workspace.

```jsonl
{"type":"apply_external_source","request_id":4,"source":{"kind":"video","path":"C:/Example/clip.mov","position_us":2000000},"path":"C:/Example/look.cube","output":"srgb"}
{"type":"apply_external_source","request_id":5,"source":{"kind":"image","path":"C:/Example/chart.png","sha256":"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"},"path":"C:/Example/look.cube","output":"input_color"}
```

Replace sample paths, hashes and IDs with real values. Issue the requests separately and wait for a reply between operations.

## 6. Localization, shutdown and errors

When a language is unsupported, keep the current language and report the actual active_locale. During normal shutdown, all tools share a window of about 500 ms. Handle unexpected EOF even with closing notifications enabled.

```jsonl
{"type":"locale","request_id":7,"locale":"ja-JP"}
{"type":"locale_result","request_id":7,"requested_locale":"ja-JP","active_locale":"zh-CN","outcome":"unsupported"}
{"type":"closing","pending_request_id":null}
{"type":"closing_ack"}
```

| Code | Recovery |
|---|---|
| NO_INPUT, FRAME_NOT_READY, FRAME_UNAVAILABLE, FRAME_CHANGED | Wait for a visible frame and let the user retry |
| ASSET_PENDING | Verify and acknowledge the previous frame |
| BUSY, REQUEST_TIMEOUT | Check the earlier operation before retrying. Avoid tight polling |
| INVALID_REQUEST_ID, REQUEST_EXPIRED | Review session state and allocate a new ID |
| UNSUPPORTED_OPERATION | Check manifest and handshake capabilities |
| CAPTURE_EXPIRED, SOURCE_UNAVAILABLE | Confirm the source and playback position and capture again |
| INVALID_LUT, APPLY_FAILED | Check grid, file size, access, session ownership and output encoding |

Provide a fallback for unknown codes. Do not drive control flow by parsing the human-readable message.
