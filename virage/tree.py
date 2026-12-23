"""The game's processes: the one the runner starts and every process it starts in turn.

A port may be a launcher that runs the engine in a child process, and an engine may start
itself again in a new one. All of them are the game, so none is background load.

The started process goes into a job object: whatever it starts from then on is in the job
too, however briefly the process in between lives. A process started before that, or one
that left the job, is found by its parent id. The runner keeps a handle to every process
found, so Windows cannot give its id to another program during the run.
"""

import ctypes
import math
from ctypes import wintypes

PROCESS_ACCESS = 0x0001 | 0x0100 | 0x1000  # terminate and set quota (for the job), query
TH32CS_SNAPPROCESS = 0x2
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
JOB_BASIC_PROCESS_ID_LIST = 3
JOB_EXTENDED_LIMIT_INFORMATION = 9
JOB_OBJECT_LIMIT_BREAKAWAY_OK = 0x0800
MAX_JOB_PROCESSES = 1024


class _ProcessEntry(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class _JobProcesses(ctypes.Structure):
    _fields_ = [
        ("assigned", wintypes.DWORD),
        ("listed", wintypes.DWORD),
        ("ids", ctypes.c_size_t * MAX_JOB_PROCESSES),
    ]


class _JobLimits(ctypes.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION; only the flags are used."""

    _fields_ = [
        ("times", ctypes.c_int64 * 2),
        ("flags", wintypes.DWORD),
        ("rest", ctypes.c_size_t * 15),
    ]


def _kernel32():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    kernel32.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_ProcessEntry))
    kernel32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_ProcessEntry))
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.GetProcessTimes.argtypes = (wintypes.HANDLE, *[ctypes.POINTER(wintypes.FILETIME)] * 4)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    kernel32.SetInformationJobObject.argtypes = (
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    )
    kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel32.QueryInformationJobObject.argtypes = (
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_void_p,
    )
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    return kernel32


class ProcessTree:
    def __init__(self, root_pid):
        self.kernel32 = _kernel32()
        self.job = self.kernel32.CreateJobObjectW(None, None)
        # A port may start a process outside its job, which Windows refuses without this.
        limits = _JobLimits(flags=JOB_OBJECT_LIMIT_BREAKAWAY_OK)
        self.kernel32.SetInformationJobObject(
            self.job, JOB_EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits), ctypes.sizeof(limits)
        )
        # Process id to creation time. Without a time, no process counts as its child.
        self.created = {root_pid: math.inf}
        self.join(root_pid)
        # A process it started before it was in the job.
        self.pids()

    def join(self, pid, parent_created=0):
        """Takes in process `pid`, unless it is older than its parent: then its real parent
        had the same id before."""
        process = self.kernel32.OpenProcess(PROCESS_ACCESS, False, pid)
        if not process:
            return False
        times = [wintypes.FILETIME() for _ in range(4)]
        known = self.kernel32.GetProcessTimes(process, *(ctypes.byref(time) for time in times))
        created = times[0].dwHighDateTime << 32 | times[0].dwLowDateTime
        if not known or created < parent_created:
            self.kernel32.CloseHandle(process)
            return False
        # Fails for a process that is in the job already, which is fine. The handle stays
        # open until the runner ends: see above.
        self.kernel32.AssignProcessToJobObject(self.job, process)
        self.created[pid] = created
        return True

    def pids(self):
        """The ids of all processes of the game so far, ended ones too: the load counters
        can still list those."""
        for pid in self.job_pids() - self.created.keys():
            self.join(pid)
        processes = self.processes()
        found = True
        while found:
            # A process found now can be the parent of another.
            found = [
                pid
                for pid, parent in processes
                if pid not in self.created
                and parent in self.created
                and self.join(pid, self.created[parent])
            ]
        return set(self.created)

    def job_pids(self):
        listed = _JobProcesses()
        self.kernel32.QueryInformationJobObject(
            self.job, JOB_BASIC_PROCESS_ID_LIST, ctypes.byref(listed), ctypes.sizeof(listed), None
        )
        return set(listed.ids[: listed.listed])

    def processes(self):
        """(id, parent id) of every process on the PC."""
        snapshot = self.kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if snapshot == INVALID_HANDLE_VALUE:
            return []
        entry = _ProcessEntry(dwSize=ctypes.sizeof(_ProcessEntry))
        found = []
        more = self.kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            found.append((entry.th32ProcessID, entry.th32ParentProcessID))
            more = self.kernel32.Process32NextW(snapshot, ctypes.byref(entry))
        self.kernel32.CloseHandle(snapshot)
        return found
