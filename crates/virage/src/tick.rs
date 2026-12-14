//! Running our code on the game's script thread, once per script update.
//!
//! The game runs each script function through `script_call` (RVA 0x3DE1F10:
//! thread, function, argc, args, ret, retc). We hook it and tick right after the
//! outermost call on the thread returns, as ScriptHook VI does: natives called there see
//! the script thread the engine set up.

use std::cell::Cell;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::Instant;

use crate::{hook, memory, natives};

const SCRIPT_CALL: usize = 0x3DE1F10;
/// push r15; push r14; push r12; push rsi; push rdi; push rbp; push rbx; sub rsp, 30h
const SCRIPT_CALL_PROLOGUE: [u8; 14] = [
    0x41, 0x57, 0x41, 0x56, 0x41, 0x54, 0x56, 0x57, 0x55, 0x53, 0x48, 0x83, 0xEC, 0x30,
];

type ScriptCall = unsafe extern "C" fn(usize, usize, u32, usize, usize, u32) -> i64;

static ORIGINAL: AtomicUsize = AtomicUsize::new(0);

thread_local! {
    static DEPTH: Cell<u32> = const { Cell::new(0) };
}

unsafe extern "C" fn script_call(
    thread: usize,
    function: usize,
    argc: u32,
    args: usize,
    ret: usize,
    retc: u32,
) -> i64 {
    DEPTH.with(|d| d.set(d.get() + 1));
    let original: ScriptCall = unsafe { core::mem::transmute(ORIGINAL.load(Ordering::Acquire)) };
    let result = unsafe { original(thread, function, argc, args, ret, retc) };
    let outermost = DEPTH.with(|d| {
        d.set(d.get() - 1);
        d.get() == 0
    });
    if outermost {
        on_tick();
        crate::script::tick();
    }
    result
}

struct Probe {
    started: Instant,
    last: Option<Instant>,
}

static PROBE: std::sync::Mutex<Option<Probe>> = std::sync::Mutex::new(None);

/// Research: VIRAGE_NATIVE_PROBE=1 logs the player's position once a second after 40 s.
fn on_tick() {
    let Ok(mut probe) = PROBE.try_lock() else {
        return;
    };
    let Some(probe) = probe.as_mut() else { return };
    if probe.started.elapsed().as_secs() < 40
        || probe.last.is_some_and(|t| t.elapsed().as_secs() < 1)
    {
        return;
    }
    probe.last = Some(Instant::now());
    // SAFETY: on the script thread, right after the game's own script call.
    let ped = natives::player::ped_id();
    let position = natives::entity::coords(ped, true);
    eprintln!("virage: tick: player ped {:x?} at {:.1?}", ped.0, position);
}

/// Hooks `script_call`. Returns false, changing nothing, if its code is not as expected.
pub fn install(base: usize) -> bool {
    natives::set_base(base);
    let target = base + SCRIPT_CALL;
    if !memory::matches(target, &SCRIPT_CALL_PROLOGUE) {
        eprintln!("virage: script_call: unexpected code, no tick");
        return false;
    }
    if std::env::var_os("VIRAGE_NATIVE_PROBE").is_some_and(|v| v == "1") {
        *PROBE.lock().unwrap() = Some(Probe {
            started: Instant::now(),
            last: None,
        });
    }
    let Some(trampoline) = hook::install(
        target,
        SCRIPT_CALL_PROLOGUE.len(),
        script_call as *const () as usize,
    ) else {
        return false;
    };
    ORIGINAL.store(trampoline, Ordering::Release);
    eprintln!("virage: tick after script_call");
    true
}
