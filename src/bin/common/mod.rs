use djscope_plugin_sdk::{self as sdk, Host, LocaleOutcome, Output, Tool};
use serde_json::{Value, json};
use std::{
    env,
    error::Error,
    io::{self, Write},
    path::PathBuf,
};

enum State {
    Idle,
    Capturing(u64),
    Applying(u64, u64),
}

fn receipt(id: &str, value: Value) -> Result<(), Box<dyn Error>> {
    let path = env::var_os("DJSCOPE_PLUGIN_EXAMPLE_RECEIPT")
        .map(PathBuf::from)
        .unwrap_or_else(|| {
            env::temp_dir().join(format!(
                "djscope-{}.json",
                id.strip_prefix("com.example.").unwrap_or(id)
            ))
        });
    let mut file = tempfile::NamedTempFile::new_in(path.parent().ok_or("invalid receipt path")?)?;
    serde_json::to_writer_pretty(&mut file, &value)?;
    file.flush()?;
    file.persist(path)?;
    Ok(())
}

fn language(tag: &str) -> Option<&'static str> {
    ["en-US", "zh-CN"]
        .into_iter()
        .find(|v| tag.eq_ignore_ascii_case(v))
}

pub fn run(id: &str, cube: Option<&[u8]>) -> Result<(), Box<dyn Error>> {
    let mut args = env::args_os().skip(1);
    if args.next().as_deref() != Some("--connect-stdio".as_ref()) {
        return Err("Open from the DJScope plugin menu".into());
    }
    let dir = PathBuf::from(args.next().ok_or("Missing session directory")?);
    let (mut input, mut output) = (io::stdin().lock(), io::stdout().lock());
    let Some(Host::Hello {
        protocol_major,
        tool_id,
        capabilities,
        locale,
    }) = sdk::receive(&mut input)?
    else {
        return Err("Expected hello".into());
    };
    let mut required = vec!["frame.capture", "asset.received"];
    if cube.is_some() {
        required.push("scope.apply_lut");
    }
    let offered = |name: &str| capabilities.iter().any(|v| v == name);
    if protocol_major != sdk::VERSION || tool_id != id || !required.iter().copied().all(offered) {
        return Err("Incompatible session".into());
    }
    let mut active = language(&locale).unwrap_or("en-US");
    let locales = offered("ui.locale");
    let closing = offered("session.closing");
    required.extend(
        ["ui.locale", "session.closing"]
            .into_iter()
            .filter(|s| offered(s)),
    );
    let mut send = |message| sdk::send(&mut output, &message);
    send(Tool::Ready {
        protocol_major,
        tool_id,
        capabilities: required.into_iter().map(String::from).collect(),
    })?;
    let mut state = State::Idle;
    let mut ids = 1..(1u64 << 63);
    while let Some(msg) = sdk::receive(&mut input)? {
        match msg {
            Host::Activate if matches!(state, State::Idle) => {
                let request_id = ids.next().ok_or("ID exhausted")?;
                send(Tool::Capture { request_id })?;
                state = State::Capturing(request_id);
            }
            Host::Captured {
                request_id,
                capture_id,
                asset,
                metadata,
                timestamp_us,
            } if matches!(state,State::Capturing(n) if n==request_id) => {
                // Process the verified bytes before acknowledging. Never retain the input.
                sdk::copy_frame(&dir, capture_id, &asset, io::sink())?;
                send(Tool::Received { capture_id })?;
                if let Some(data) = cube {
                    let request_id = ids.next().ok_or("ID exhausted")?;
                    let asset = sdk::publish_lut(&dir, request_id, data)?;
                    send(Tool::Apply {
                        request_id,
                        capture_id,
                        asset,
                        output: Output::InputColor,
                    })?;
                    state = State::Applying(request_id, capture_id);
                } else {
                    receipt(
                        id,
                        json!({"capture_id":capture_id,"bytes":asset.bytes,"sha256":asset.sha256,"timestamp_us":timestamp_us,"payload_kind":metadata["payload"]["kind"],"active_locale":active}),
                    )?;
                    state = State::Idle;
                }
            }
            Host::Applied {
                request_id,
                capture_id,
                result_id,
                timestamp_us,
            } if matches!(state,State::Applying(n,c) if (n,c)==(request_id,capture_id)) => {
                receipt(
                    id,
                    json!({"result_id":result_id,"capture_id":capture_id,"timestamp_us":timestamp_us}),
                )?;
                state = State::Idle;
            }
            Host::Error {
                request_id, code, ..
            } if matches!(state,State::Capturing(n)|State::Applying(n,_) if n==request_id) => {
                receipt(id, json!({"error":code}))?;
                state = State::Idle;
            }
            Host::Locale { request_id, locale } if locales => {
                let outcome = if let Some(tag) = language(&locale) {
                    active = tag;
                    LocaleOutcome::Applied
                } else {
                    LocaleOutcome::Unsupported
                };
                send(Tool::LocaleResult {
                    request_id,
                    requested_locale: locale,
                    active_locale: active.into(),
                    outcome,
                })?;
            }
            Host::Closing { .. } => {
                if closing {
                    send(Tool::ClosingAck)?;
                }
                break;
            }
            Host::Activate => {} // Coalesce repeated clicks while busy.
            _ => return Err("Unexpected reply or request ID".into()),
        }
    }
    Ok(())
}
