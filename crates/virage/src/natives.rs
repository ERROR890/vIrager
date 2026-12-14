//! Calling the game's script natives directly.
//!
//! Each native is a handler in the title's image taking the script VM's call context
//! (`args`, `ret`, `argc`, `retc`), as the VM's native-call opcode builds it. Handler
//! addresses and argument layouts come from ScriptHook VI's native table for this build
//! (natives/1794606036.json; entities take two 8-byte cells), credited to ScriptHook VI.
//! A vector comes back packed in the first 16 bytes of the result.

use std::sync::atomic::{AtomicUsize, Ordering};

#[repr(C)]
struct Context {
    args: *mut u64,
    ret: *mut u64,
    argc: u32,
    retc: u32,
}

type Handler = unsafe extern "C" fn(*mut Context);

static BASE: AtomicUsize = AtomicUsize::new(0);

pub fn set_base(base: usize) {
    BASE.store(base, Ordering::Release);
}

/// Calls the handler at `rva` with `args`; returns its first `N` result cells.
///
/// # Safety
/// Only on the game's script thread, during a tick, with the argument layout the native
/// expects.
pub unsafe fn call<const N: usize>(rva: usize, args: &mut [u64]) -> [u64; N] {
    let mut ret = [0u64; 4];
    let mut context = Context { args: args.as_mut_ptr(), ret: ret.as_mut_ptr(), argc: args.len() as u32, retc: 3 };
    let handler: Handler = unsafe { core::mem::transmute(BASE.load(Ordering::Acquire) + rva) };
    unsafe { handler(&mut context) };
    let mut out = [0u64; N];
    out.copy_from_slice(&ret[..N]);
    out
}

/// A script entity reference: two cells.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Entity(pub [u64; 2]);

pub fn float(cell: u64) -> f32 {
    f32::from_bits(cell as u32)
}

/// A vector the handler returns packed (16 bytes: x, y, z, w), as the engine lays it out.
pub fn vector(cells: [u64; 2]) -> [f32; 3] {
    [float(cells[0]), float(cells[0] >> 32), float(cells[1])]
}

pub mod player {
    use super::*;

    /// PLAYER_PED_ID.
    pub unsafe fn ped_id() -> Entity {
        Entity(unsafe { call::<2>(0x4504480, &mut []) })
    }
}

pub mod entity {
    use super::*;

    /// GET_ENTITY_COORDS(entity, alive).
    pub unsafe fn coords(entity: Entity, alive: bool) -> [f32; 3] {
        let ret = unsafe { call::<2>(0x3C09D00, &mut [entity.0[0], entity.0[1], alive as u64]) };
        vector(ret)
    }
}
