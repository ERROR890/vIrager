//! VIrage's in-game DLL for GTA VI 1.0.2.1.
//!
//! Victory and Kelvaroq load each DLL in their LOAD_DLLS list and call
//! `victory_on_title_mapped` or `kelvaroq_on_title_mapped` once the title is mapped, before
//! any of its code runs: that is when the boot patches go in (`boot`).
//!
//! A port that calls neither (one that loads DLLs from a mods folder: record.py
//! --mods-dir puts this DLL there for the run, with BENCHMARK_BOOT_FALLBACK=1) gets the
//! same patches from a thread started when this DLL loads: it finds the title's image in
//! memory (`title`) and patches it as soon as its code reads as expected. With
//! --scripthook that thread also starts ScriptHook VI from the run's folder, as nothing
//! else loads it then. record.py --inject gets here too: it loads this DLL into the port
//! itself, so the port needs no DLL list at all (the approach of BenchFlight,
//! https://github.com/fixafail/BenchFlight; ideas only, none of its code).

mod boot;
mod flight;
mod hook;
mod memory;
mod natives;
mod present;
mod script;
mod stats;
mod tick;
mod title;

use std::sync::atomic::{AtomicBool, Ordering};

use windows_sys::Win32::Foundation::{HINSTANCE, TRUE};
use windows_sys::Win32::System::SystemServices::DLL_PROCESS_ATTACH;
use windows_sys::core::BOOL;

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
    let Some(title) = (unsafe { title.as_ref() }) else {
        return 1;
    };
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
    if activate(title.image_base as usize) {
        0
    } else {
        2
    }
}

/// The boot patches, then, in flight mode, our own tick, frame capture and counters.
fn activate(base: usize) -> bool {
    if !boot::install(base) {
        return false;
    }
    // Our own tick, for the flyover without ScriptHook (VIRAGE_FLIGHT=1).
    // Both take script_call, which ScriptHook VI hooks too: the runner loads one or the other.
    if flight_mode() && tick::install(base) {
        script::start(base, flight::run);
        // Frames and process counters: ScriptHook VI's probe is not loaded in this mode.
        std::thread::spawn(present::install);
        stats::start();
    }
    true
}

fn flight_mode() -> bool {
    std::env::var_os("VIRAGE_FLIGHT").is_some_and(|v| v == "1")
}

#[unsafe(no_mangle)]
pub extern "C" fn victory_on_title_mapped(title: *const TitleInfo) -> i32 {
    on_title_mapped(title)
}

#[unsafe(no_mangle)]
pub extern "C" fn kelvaroq_on_title_mapped(title: *const TitleInfo) -> i32 {
    on_title_mapped(title)
}

/// Loads ScriptHook VI from BENCHMARK_SHVI_ROOT\\shvi and starts it: in a mods folder,
/// nothing else does.
fn start_scripthook() {
    use std::os::windows::ffi::OsStrExt;
    use windows_sys::Win32::System::LibraryLoader::{GetProcAddress, LoadLibraryW};
    let Some(root) = std::env::var_os("BENCHMARK_SHVI_ROOT") else {
        eprintln!("virage: BENCHMARK_SHVI_ROOT is not set; ScriptHook VI not loaded");
        return;
    };
    let path = std::path::Path::new(&root)
        .join("shvi")
        .join("shvi_core.dll");
    let wide: Vec<u16> = path.as_os_str().encode_wide().chain([0]).collect();
    // SAFETY: a NUL-terminated path; outside DllMain, so not under the loader lock.
    let core = unsafe { LoadLibraryW(wide.as_ptr()) };
    if core.is_null() {
        eprintln!("virage: {} not loaded", path.display());
        return;
    }
    // SAFETY: shvi_core_start takes nothing and returns an int.
    let Some(start) = (unsafe { GetProcAddress(core, c"shvi_core_start".as_ptr().cast()) }) else {
        eprintln!("virage: shvi_core_start missing");
        return;
    };
    let start: unsafe extern "C" fn() -> i32 = unsafe { core::mem::transmute(start) };
    eprintln!("virage: ScriptHook VI started ({})", unsafe { start() });
}

fn fallback() {
    // In flight mode this DLL flies the route itself: ScriptHook VI stays unloaded.
    if !flight_mode() {
        std::thread::spawn(start_scripthook);
    }
    let Some(header) = title::read_file_header() else {
        return;
    };
    // Polls every millisecond while the game starts, so the patches land before its first
    // screens; a slow port gets up to 15 minutes, polled less often after the first two.
    let started = std::time::Instant::now();
    loop {
        let waited = started.elapsed().as_secs();
        if waited >= 900 {
            eprintln!("virage: the title never appeared in memory; nothing patched");
            return;
        }
        if CLAIMED.load(Ordering::Acquire) {
            return;
        }
        if let Some(base) = title::find(&header)
            && memory::matches(base + boot::SUBMIT_GRAPH.0, boot::SUBMIT_GRAPH.1)
        {
            if CLAIMED.swap(true, Ordering::AcqRel) {
                return;
            }
            eprintln!(
                "virage: patching from the load-time thread (the port made no mapped-title call)"
            );
            activate(base);
            return;
        }
        std::thread::sleep(std::time::Duration::from_millis(if waited < 120 {
            1
        } else {
            250
        }));
    }
}

#[unsafe(no_mangle)]
pub extern "system" fn DllMain(
    _module: HINSTANCE,
    reason: u32,
    _reserved: *mut core::ffi::c_void,
) -> BOOL {
    // Only starts a thread: the loader lock is held here.
    if reason == DLL_PROCESS_ATTACH
        && std::env::var_os("BENCHMARK_BOOT_FALLBACK").is_some_and(|v| v == "1")
    {
        std::thread::spawn(fallback);
    }
    TRUE
}
