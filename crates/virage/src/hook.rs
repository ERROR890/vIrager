//! A minimal function hook: the target's first bytes jump to our function, and a
//! trampoline runs those bytes before jumping back.
//!
//! Only for targets whose first `stolen` bytes are whole, position-independent instructions
//! (checked against the expected bytes by the caller).

use windows_sys::Win32::System::Memory::{
    MEM_COMMIT, MEM_RESERVE, PAGE_EXECUTE_READWRITE, VirtualAlloc,
};

use crate::memory::write;

/// `jmp [rip+0]` followed by the absolute address: 14 bytes, reaches anywhere.
fn absolute_jump(to: usize) -> [u8; 14] {
    let mut bytes = [0xFF, 0x25, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
    bytes[6..].copy_from_slice(&(to as u64).to_le_bytes());
    bytes
}

/// Sends calls to `target` to `detour`; returns the address that runs the original.
pub fn install(target: usize, stolen: usize, detour: usize) -> Option<usize> {
    assert!(stolen >= 14);
    // SAFETY: a fresh executable allocation, written before anything calls it.
    let trampoline = unsafe {
        VirtualAlloc(
            core::ptr::null(),
            stolen + 14,
            MEM_COMMIT | MEM_RESERVE,
            PAGE_EXECUTE_READWRITE,
        )
    };
    if trampoline.is_null() {
        return None;
    }
    let trampoline = trampoline as usize;
    // SAFETY: the stolen bytes were checked readable and as expected by the caller.
    unsafe {
        core::ptr::copy_nonoverlapping(target as *const u8, trampoline as *mut u8, stolen);
        core::ptr::copy_nonoverlapping(
            absolute_jump(target + stolen).as_ptr(),
            (trampoline + stolen) as *mut u8,
            14,
        );
    }
    let mut patch = vec![0x90u8; stolen];
    patch[..14].copy_from_slice(&absolute_jump(detour));
    write(target, &patch).then_some(trampoline)
}
