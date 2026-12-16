//! DJScope v1 public wire types and bounded asset I/O.
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::{
    fs,
    io::{self, Read, Write},
    path::{Path, PathBuf},
};

pub const VERSION: u32 = 1;
pub const MAX_FRAME: u64 = 256 << 20;
pub const MAX_LUT: u64 = 32 << 20;
pub const MAX_MESSAGE: usize = 65536;

#[derive(Debug, Deserialize, Serialize)]
pub struct Asset {
    pub bytes: u64,
    pub sha256: String,
}

#[derive(Debug, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum Host {
    Hello {
        protocol_major: u32,
        tool_id: String,
        capabilities: Vec<String>,
        locale: String,
    },
    Activate,
    Locale {
        request_id: u64,
        locale: String,
    },
    Captured {
        request_id: u64,
        capture_id: u64,
        asset: Asset,
        metadata: serde_json::Value,
        timestamp_us: u64,
    },
    Applied {
        request_id: u64,
        capture_id: u64,
        result_id: String,
        timestamp_us: u64,
    },
    Completed {
        request_id: u64,
    },
    Error {
        request_id: u64,
        code: String,
        message: String,
    },
    Closing {
        pending_request_id: Option<u64>,
    },
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Output {
    InputColor,
    Srgb,
    Bt709,
    Gamma22,
    Bt1886,
    Linear,
    Pq,
    Hlg,
    DavinciIntermediate,
}

#[derive(Debug, Serialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum Source {
    Image { path: PathBuf, sha256: String },
    Video { path: PathBuf, position_us: u64 },
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum LocaleOutcome {
    Applied,
    Unsupported,
}

#[derive(Debug, Serialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum Tool {
    Ready {
        protocol_major: u32,
        tool_id: String,
        capabilities: Vec<String>,
    },
    Capture {
        request_id: u64,
    },
    Received {
        capture_id: u64,
    },
    Apply {
        request_id: u64,
        capture_id: u64,
        asset: Asset,
        output: Output,
    },
    ApplyFile {
        request_id: u64,
        capture_id: u64,
        path: PathBuf,
        output: Output,
    },
    ApplyExternalSource {
        request_id: u64,
        source: Source,
        path: PathBuf,
        output: Output,
    },
    OpenVideo {
        request_id: u64,
    },
    SetLutEnabled {
        request_id: u64,
        result_id: String,
        enabled: bool,
    },
    LocaleResult {
        request_id: u64,
        requested_locale: String,
        active_locale: String,
        outcome: LocaleOutcome,
    },
    ClosingAck,
}

fn invalid(why: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, why.to_owned())
}

/// A clean EOF is only valid before a new header.
pub fn receive(r: &mut impl Read) -> io::Result<Option<Host>> {
    let mut header = [0u8; 4];
    loop {
        match r.read(&mut header[..1]) {
            Ok(0) => return Ok(None),
            Ok(_) => break,
            Err(e) if e.kind() == io::ErrorKind::Interrupted => continue,
            Err(e) => return Err(e),
        }
    }
    r.read_exact(&mut header[1..])?;
    let size = u32::from_le_bytes(header) as usize;
    if !(1..=MAX_MESSAGE).contains(&size) {
        return Err(invalid("invalid message length"));
    }
    let mut buf = vec![0; size];
    r.read_exact(&mut buf)?;
    Ok(Some(serde_json::from_slice(&buf)?))
}

pub fn send(w: &mut impl Write, msg: &Tool) -> io::Result<()> {
    let data = serde_json::to_vec(msg)?;
    if data.len() > MAX_MESSAGE {
        return Err(invalid("message too long"));
    }
    w.write_all(&(data.len() as u32).to_le_bytes())?;
    w.write_all(&data)?;
    w.flush()
}

/// Sink receives untrusted bytes. Do not use them until this function succeeds.
pub fn copy_frame(dir: &Path, id: u64, asset: &Asset, mut sink: impl Write) -> io::Result<()> {
    let path = dir.join(format!("frame-{id}.bin"));
    if !(1..=MAX_FRAME).contains(&asset.bytes) || !fs::symlink_metadata(&path)?.is_file() {
        return Err(invalid("invalid frame"));
    }
    let mut options = fs::OpenOptions::new();
    options.read(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        options.custom_flags(0x00200000); // FILE_FLAG_OPEN_REPARSE_POINT
    }
    #[cfg(target_os = "macos")]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.custom_flags(0x100); // O_NOFOLLOW on Darwin
    }
    let file = options.open(path)?;
    let meta = file.metadata()?;
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if meta.file_attributes() & 0x400 != 0 {
            return Err(invalid("reparse point"));
        }
    }
    if !meta.is_file() || meta.len() != asset.bytes {
        return Err(invalid("frame length"));
    }
    let mut source = file.take(asset.bytes + 1);
    let mut hash = Sha256::new();
    let mut block = [0; 32768];
    let mut total = 0;
    loop {
        let n = source.read(&mut block)?;
        if n == 0 {
            break;
        }
        total += n as u64;
        if total > asset.bytes {
            return Err(invalid("frame grew"));
        }
        hash.update(&block[..n]);
        sink.write_all(&block[..n])?;
    }
    if total != asset.bytes || format!("{:x}", hash.finalize()) != asset.sha256 {
        return Err(invalid("frame checksum"));
    }
    Ok(())
}

/// Publish completely before sending Apply. Never overwrite an earlier request.
pub fn publish_lut(dir: &Path, request_id: u64, data: &[u8]) -> io::Result<Asset> {
    if data.is_empty() || data.len() as u64 > MAX_LUT {
        return Err(invalid("LUT size"));
    }
    let mut file = tempfile::NamedTempFile::new_in(dir)?;
    file.write_all(data)?;
    file.flush()?;
    file.persist_noclobber(dir.join(format!("lut-{request_id}.cube")))?;
    Ok(Asset {
        bytes: data.len() as u64,
        sha256: format!("{:x}", Sha256::digest(data)),
    })
}
