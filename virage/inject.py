"""Load a DLL into a running process: --inject puts virage.dll into the port this way, so
the port needs no DLL list of its own.

The usual Windows way: write the DLL's path into the process, then start a thread there at
LoadLibraryW. kernel32 sits at the same address in every process of a boot, so the address
found here is valid there. The idea of loading the benchmark into an unpatched port comes
from BenchFlight (https://github.com/fixafail/BenchFlight); none of its code is used.
"""

import ctypes
from ctypes import wintypes

PROCESS_ACCESS = (
    0x0002 | 0x0008 | 0x0010 | 0x0020 | 0x0400
)  # create thread, VM op/read/write, query
MEM_COMMIT_RESERVE = 0x1000 | 0x2000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04
WAIT_OBJECT_0 = 0


def _kernel32():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.VirtualAllocEx.restype = ctypes.c_void_p
    kernel32.VirtualAllocEx.argtypes = (
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.c_size_t,
        wintypes.DWORD,
        wintypes.DWORD,
    )
    kernel32.VirtualFreeEx.argtypes = (
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.c_size_t,
        wintypes.DWORD,
    )
    kernel32.WriteProcessMemory.argtypes = (
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t),
    )
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    kernel32.GetProcAddress.restype = ctypes.c_void_p
    kernel32.GetProcAddress.argtypes = (wintypes.HMODULE, ctypes.c_char_p)
    kernel32.CreateRemoteThread.restype = wintypes.HANDLE
    kernel32.CreateRemoteThread.argtypes = (
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_void_p,
    )
    kernel32.GetExitCodeThread.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    return kernel32


def inject(pid: int, dll: str, timeout_ms: int = 10_000) -> None:
    """Loads `dll` (an absolute path) into process `pid`; raises OSError if it cannot."""
    kernel32 = _kernel32()

    def fail(what):
        raise OSError(f"Cannot load {dll} into PID {pid}: {what} (error {ctypes.get_last_error()})")

    process = kernel32.OpenProcess(PROCESS_ACCESS, False, pid)
    if not process:
        fail("OpenProcess")
    try:
        data = (dll + "\0").encode("utf-16-le")
        remote = kernel32.VirtualAllocEx(
            process, None, len(data), MEM_COMMIT_RESERVE, PAGE_READWRITE
        )
        if not remote:
            fail("VirtualAllocEx")
        try:
            written = ctypes.c_size_t()
            if not kernel32.WriteProcessMemory(
                process, remote, data, len(data), ctypes.byref(written)
            ):
                fail("WriteProcessMemory")
            load = kernel32.GetProcAddress(
                kernel32.GetModuleHandleW("kernel32.dll"), b"LoadLibraryW"
            )
            thread = kernel32.CreateRemoteThread(process, None, 0, load, remote, 0, None)
            if not thread:
                fail("CreateRemoteThread")
            try:
                if kernel32.WaitForSingleObject(thread, timeout_ms) != WAIT_OBJECT_0:
                    fail("LoadLibraryW did not return")
                module = wintypes.DWORD()
                kernel32.GetExitCodeThread(thread, ctypes.byref(module))
                # The low 32 bits of the module handle: 0 means LoadLibraryW failed.
                if not module.value:
                    fail("LoadLibraryW returned no module")
            finally:
                kernel32.CloseHandle(thread)
        finally:
            kernel32.VirtualFreeEx(process, remote, 0, MEM_RELEASE)
    finally:
        kernel32.CloseHandle(process)
