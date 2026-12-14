//! Finding the title's image in memory when the port does not say where it is.

use std::io::Read;

use windows_sys::Win32::System::Memory::{MEM_COMMIT, MEMORY_BASIC_INFORMATION, VirtualQuery};

use crate::memory::readable;

/// The two PE header values that identify the title's image in memory.
pub struct Header {
    time_date_stamp: u32,
    size_of_image: u32,
}

fn parse(bytes: &[u8]) -> Option<Header> {
    let pe = u32::from_le_bytes(bytes.get(0x3C..0x40)?.try_into().ok()?) as usize;
    if bytes.get(pe..pe + 4)? != b"PE\0\0" {
        return None;
    }
    let field = |at: usize| Some(u32::from_le_bytes(bytes.get(at..at + 4)?.try_into().ok()?));
    Some(Header {
        time_date_stamp: field(pe + 8)?,
        size_of_image: field(pe + 0x18 + 0x38)?,
    })
}

/// The header of the file BENCHMARK_GAME_EXE names.
pub fn read_file_header() -> Option<Header> {
    let path = std::env::var_os("BENCHMARK_GAME_EXE")?;
    let mut bytes = vec![0; 4096];
    let got = std::fs::File::open(path).ok()?.read(&mut bytes).ok()?;
    bytes.truncate(got);
    parse(&bytes)
}

fn is_title(base: usize, header: &Header) -> bool {
    if !readable(base, 0x1000) {
        return false;
    }
    // SAFETY: the first page is committed and readable.
    let page = unsafe { core::slice::from_raw_parts(base as *const u8, 0x1000) };
    page.starts_with(b"MZ")
        && parse(page).is_some_and(|h| {
            h.time_date_stamp == header.time_date_stamp && h.size_of_image == header.size_of_image
        })
}

/// The base of the title's image, once it is mapped.
pub fn find(header: &Header) -> Option<usize> {
    let mut at = 0usize;
    loop {
        let mut region: MEMORY_BASIC_INFORMATION = unsafe { core::mem::zeroed() };
        // SAFETY: VirtualQuery only describes the address space.
        let got = unsafe {
            VirtualQuery(
                at as *const _,
                &mut region,
                size_of::<MEMORY_BASIC_INFORMATION>(),
            )
        };
        if got == 0 {
            return None;
        }
        let base = region.BaseAddress as usize;
        if region.State == MEM_COMMIT
            && base == region.AllocationBase as usize
            && is_title(base, header)
        {
            return Some(base);
        }
        at = base.checked_add(region.RegionSize)?;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_a_pe_header() {
        let mut bytes = vec![0u8; 0x200];
        bytes[..2].copy_from_slice(b"MZ");
        bytes[0x3C..0x40].copy_from_slice(&0x80u32.to_le_bytes());
        bytes[0x80..0x84].copy_from_slice(b"PE\0\0");
        bytes[0x88..0x8C].copy_from_slice(&0x1234u32.to_le_bytes());
        bytes[0x80 + 0x50..0x80 + 0x54].copy_from_slice(&0x9000u32.to_le_bytes());
        let header = parse(&bytes).unwrap();
        assert_eq!(
            (header.time_date_stamp, header.size_of_image),
            (0x1234, 0x9000)
        );
    }

    #[test]
    fn refuses_a_non_pe_file() {
        assert!(parse(&[0u8; 0x200]).is_none());
    }
}
