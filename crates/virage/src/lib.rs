//! VIrage's in-game DLL for GTA VI 1.0.2.1.
//!
//! Victory and Kelvaroq load each DLL in their LOAD_DLLS list and call
//! `victory_on_title_mapped` or `kelvaroq_on_title_mapped` once the title is mapped, before
//! any of its code runs: that is when the boot patches go in (`boot`).
//!
//! A port that calls neither (one that loads DLLs from a mods folder, record.py
//! --mods-dir, BENCHMARK_BOOT_FALLBACK=1) gets the same patches from a thread started when
//! this DLL loads: it finds the title's image in memory (`title`) and patches it as soon as
//! its code reads as expected.

mod boot;
mod memory;
mod title;

use std::sync::atomic::{AtomicBool, Ordering};

use windows_sys::Win32::Foundation::{HINSTANCE, TRUE};
use windows_sys::core::BOOL;
use windows_sys::Win32::System::SystemServices::DLL_PROCESS_ATTACH;

/// What the port passes to `*_on_title_mapped`.
#[repr(C)]
pub struct TitleInfo {
    struct_size: u32,
    version: u32,
    image_base: *mut core::ffi::c_void,
    image_size: u64,
    exe_path: *const u16,
}

/// Set by the first path that patches the title: the port's call or the fallback thread.
static CLAIMED: AtomicBool = AtomicBool::new(false);

fn on_title_mapped(title: *const TitleInfo) -> i32 {
    // SAFETY: the port passes a valid TitleInfo or null.
    let Some(title) = (unsafe { title.as_ref() }) else { return 1 };
    if (title.struct_size as usize) < size_of::<TitleInfo>()
        || title.image_base.is_null()
        || title.image_size < boot::NEEDED_IMAGE_SIZE
    {
        return 1;
    }
    if CLAIMED.swap(true, Ordering::AcqRel) {
        return 0;
    }
    eprintln!("virage: patching from the port's mapped-title call");
    if boot::install(title.image_base as usize) { 0 } else { 2 }
}

#[unsafe(no_mangle)]
pub extern "C" fn victory_on_title_mapped(title: *const TitleInfo) -> i32 {
    on_title_mapped(title)
}

#[unsafe(no_mangle)]
pub extern "C" fn kelvaroq_on_title_mapped(title: *const TitleInfo) -> i32 {
    on_title_mapped(title)
}

fn fallback() {
    let Some(header) = title::read_file_header() else { return };
    for _ in 0..600_000 {
        if CLAIMED.load(Ordering::Acquire) {
            return;
        }
        if let Some(base) = title::find(&header)
            && memory::matches(base + boot::SUBMIT_GRAPH.0, boot::SUBMIT_GRAPH.1)
        {
            if CLAIMED.swap(true, Ordering::AcqRel) {
                return;
            }
            eprintln!("virage: patching from the load-time thread (the port made no mapped-title call)");
            boot::install(base);
            return;
        }
        std::thread::sleep(std::time::Duration::from_millis(1));
    }
}

#[unsafe(no_mangle)]
pub extern "system" fn DllMain(_module: HINSTANCE, reason: u32, _reserved: *mut core::ffi::c_void) -> BOOL {
    // Only starts a thread: the loader lock is held here.
    if reason == DLL_PROCESS_ATTACH && std::env::var_os("BENCHMARK_BOOT_FALLBACK").is_some_and(|v| v == "1") {
        std::thread::spawn(fallback);
    }
    TRUE
}
