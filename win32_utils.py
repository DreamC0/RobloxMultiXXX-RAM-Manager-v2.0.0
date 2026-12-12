# roblox_manager/win32_utils.py
"""Pure-ctypes Win32 utilities for Roblox client monitoring, safe RAM trimming,
ROBLOX_singletonEvent handle closing, and single-screen window arrangement."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import math
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
ntdll = ctypes.WinDLL("ntdll", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

PROCESS_TERMINATE = 0x0001
PROCESS_DUP_HANDLE = 0x0040
PROCESS_SET_QUOTA = 0x0100
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_ALL_ACCESS = 0x1F0FFF

DUPLICATE_CLOSE_SOURCE = 0x00000001
TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

SW_MINIMIZE = 6
SW_RESTORE = 9
SW_SHOW = 5

SWP_SHOWWINDOW = 0x0040
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010

WM_CLOSE = 0x0010
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
VK_ESCAPE = 0x1B

MONITOR_DEFAULTTONEAREST = 0x00000002
MONITORINFOF_PRIMARY = 0x00000001

PROCESS_HANDLE_INFORMATION = 51
OBJECT_NAME_INFORMATION = 1
STATUS_SUCCESS = 0x00000000
STATUS_INFO_LENGTH_MISMATCH = 0xC0000004


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", wt.LONG),
        ("dwFlags", wt.DWORD),
        ("szExeFile", wt.WCHAR * 260),
    ]


class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ("cb", wt.DWORD),
        ("PageFaultCount", wt.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


class PROCESS_HANDLE_TABLE_ENTRY_INFO(ctypes.Structure):
    _fields_ = [
        ("HandleValue", ctypes.c_size_t),
        ("HandleCount", ctypes.c_size_t),
        ("PointerCount", ctypes.c_size_t),
        ("GrantedAccess", ctypes.c_ulong),
        ("ObjectTypeIndex", ctypes.c_ulong),
        ("HandleAttributes", ctypes.c_ulong),
        ("Reserved", ctypes.c_ulong),
    ]


class UNICODE_STRING(ctypes.Structure):
    _fields_ = [
        ("Length", wt.USHORT),
        ("MaximumLength", wt.USHORT),
        ("Buffer", ctypes.c_void_p),
    ]


class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wt.DWORD), ("dwHighDateTime", wt.DWORD)]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wt.LONG),
        ("top", wt.LONG),
        ("right", wt.LONG),
        ("bottom", wt.LONG),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wt.DWORD),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", wt.LONG), ("y", wt.LONG)]


# Explicit 64-bit pointer prototypes
kernel32.GetCurrentProcess.restype = wt.HANDLE
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CloseHandle.restype = wt.BOOL
kernel32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
kernel32.TerminateProcess.restype = wt.BOOL
kernel32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = wt.HANDLE
kernel32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32FirstW.restype = wt.BOOL
kernel32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.restype = wt.BOOL
kernel32.GetProcessTimes.argtypes = [
    wt.HANDLE,
    ctypes.POINTER(FILETIME),
    ctypes.POINTER(FILETIME),
    ctypes.POINTER(FILETIME),
    ctypes.POINTER(FILETIME),
]
kernel32.GetProcessTimes.restype = wt.BOOL
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]
kernel32.CreateEventW.restype = wt.HANDLE
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
kernel32.CreateMutexW.restype = wt.HANDLE
kernel32.DuplicateHandle.argtypes = [
    wt.HANDLE,
    wt.HANDLE,
    wt.HANDLE,
    ctypes.POINTER(wt.HANDLE),
    wt.DWORD,
    wt.BOOL,
    wt.DWORD,
]
kernel32.DuplicateHandle.restype = wt.BOOL

psapi.GetProcessMemoryInfo.argtypes = [
    wt.HANDLE,
    ctypes.POINTER(PROCESS_MEMORY_COUNTERS_EX),
    wt.DWORD,
]
psapi.GetProcessMemoryInfo.restype = wt.BOOL
psapi.EmptyWorkingSet.argtypes = [wt.HANDLE]
psapi.EmptyWorkingSet.restype = wt.BOOL

ntdll.NtQueryInformationProcess.argtypes = [
    wt.HANDLE,
    ctypes.c_ulong,
    ctypes.c_void_p,
    ctypes.c_ulong,
    ctypes.POINTER(ctypes.c_ulong),
]
ntdll.NtQueryInformationProcess.restype = ctypes.c_ulong
ntdll.NtQueryObject.argtypes = [
    wt.HANDLE,
    ctypes.c_ulong,
    ctypes.c_void_p,
    ctypes.c_ulong,
    ctypes.POINTER(ctypes.c_ulong),
]
ntdll.NtQueryObject.restype = ctypes.c_ulong

user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM), wt.LPARAM]
user32.EnumWindows.restype = wt.BOOL
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL
user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindow.restype = wt.BOOL
user32.IsIconic.argtypes = [wt.HWND]
user32.IsIconic.restype = wt.BOOL
user32.IsZoomed.argtypes = [wt.HWND]
user32.IsZoomed.restype = wt.BOOL
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.ShowWindow.restype = wt.BOOL
user32.SetWindowPos.argtypes = [
    wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT
]
user32.SetWindowPos.restype = wt.BOOL
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.restype = wt.BOOL
user32.GetForegroundWindow.restype = wt.HWND
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostMessageW.restype = wt.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetCursorPos.restype = wt.BOOL
user32.MonitorFromPoint.argtypes = [POINT, wt.DWORD]
user32.MonitorFromPoint.restype = wt.HMONITOR
user32.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.POINTER(MONITORINFO)]
user32.GetMonitorInfoW.restype = wt.BOOL
user32.EnumDisplayMonitors.argtypes = [
    wt.HDC,
    ctypes.c_void_p,
    ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(RECT), wt.LPARAM),
    wt.LPARAM,
]
user32.EnumDisplayMonitors.restype = wt.BOOL

shell32.IsUserAnAdmin.restype = wt.BOOL
shell32.ShellExecuteW.argtypes = [
    wt.HWND, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, ctypes.c_int
]
shell32.ShellExecuteW.restype = wt.HINSTANCE


def enable_dpi_awareness() -> None:
    """Enable Per-Monitor v2 DPI awareness on Windows 10/11."""
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
        except Exception:
            pass


def is_admin() -> bool:
    """Return True if running elevated as Administrator."""
    try:
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin(exe_path: str, params: str = "") -> bool:
    """Relaunch the application with UAC elevation."""
    rc = shell32.ShellExecuteW(None, "runas", exe_path, params, None, SW_SHOW)
    return int(rc) > 32


# ---------------------------------------------------------------------------
# Process & RAM Enumeration
# ---------------------------------------------------------------------------

@dataclass
class ProcessInfo:
    pid: int
    exe_name: str
    hwnd: Optional[int] = None
    window_title: str = ""
    window_state: str = "Background"
    working_set_mb: float = 0.0
    private_mb: float = 0.0
    created_ts: float = 0.0


def _filetime_to_unix(ft: FILETIME) -> float:
    raw = (ft.dwHighDateTime << 32) | ft.dwLowDateTime
    if raw <= 0:
        return 0.0
    return (raw - 116444736000000000) / 10_000_000.0


def list_processes_by_name(exe_name: str = "RobloxPlayerBeta.exe") -> List[int]:
    """Return PIDs for all running processes matching exe_name."""
    target = exe_name.lower()
    pids: List[int] = []
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return pids
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == target:
                pids.append(int(entry.th32ProcessID))
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return sorted(pids)


def is_pid_alive(pid: int) -> bool:
    return bool(pid and pid in list_processes_by_name("RobloxPlayerBeta.exe"))


def get_process_memory(pid: int) -> Tuple[float, float, float]:
    """Return (working_set_mb, private_mb, created_unix_ts) for a PID."""
    h_proc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h_proc:
        h_proc = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION, False, pid)
    if not h_proc:
        return 0.0, 0.0, 0.0
    try:
        pmc = PROCESS_MEMORY_COUNTERS_EX()
        pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS_EX)
        ws_mb = 0.0
        priv_mb = 0.0
        if psapi.GetProcessMemoryInfo(h_proc, ctypes.byref(pmc), pmc.cb):
            ws_mb = pmc.WorkingSetSize / (1024.0 * 1024.0)
            priv_mb = pmc.PrivateUsage / (1024.0 * 1024.0)
        ft_c, ft_e, ft_k, ft_u = FILETIME(), FILETIME(), FILETIME(), FILETIME()
        created = 0.0
        if kernel32.GetProcessTimes(
            h_proc, ctypes.byref(ft_c), ctypes.byref(ft_e), ctypes.byref(ft_k), ctypes.byref(ft_u)
        ):
            created = _filetime_to_unix(ft_c)
        return ws_mb, priv_mb, created
    finally:
        kernel32.CloseHandle(h_proc)


def get_process_windows(target_pids: Optional[set] = None) -> Dict[int, Tuple[int, str, str]]:
    """Map PID -> (hwnd, title, window_state) for visible top-level windows."""
    result: Dict[int, Tuple[int, str, str]] = {}

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def _enum_cb(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        pid_val = int(pid.value)
        if target_pids is not None and pid_val not in target_pids:
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        if length > 0:
            user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value
        if user32.IsIconic(hwnd):
            state = "Minimized"
        elif user32.IsZoomed(hwnd):
            state = "Maximized"
        else:
            state = "Normal"
        if pid_val not in result or (title and not result[pid_val][1]):
            result[pid_val] = (hwnd, title, state)
        return True

    user32.EnumWindows(_enum_cb, 0)
    return result


def get_roblox_clients(exe_name: str = "RobloxPlayerBeta.exe") -> List[ProcessInfo]:
    """Return full status and RAM metrics for all running RobloxPlayerBeta.exe processes."""
    pids = list_processes_by_name(exe_name)
    if not pids:
        return []
    win_map = get_process_windows(set(pids))
    clients: List[ProcessInfo] = []
    for pid in pids:
        ws_mb, priv_mb, created = get_process_memory(pid)
        hwnd, title, state = win_map.get(pid, (None, "", "Background"))
        clients.append(
            ProcessInfo(
                pid=pid,
                exe_name=exe_name,
                hwnd=hwnd,
                window_title=title,
                window_state=state,
                working_set_mb=ws_mb,
                private_mb=priv_mb,
                created_ts=created,
            )
        )
    return clients


# ---------------------------------------------------------------------------
# Safe RAM Trimming (EmptyWorkingSet + stability guards)
# ---------------------------------------------------------------------------

@dataclass
class TrimResult:
    pid: int
    trimmed: bool
    skipped_reason: str = ""
    before_mb: float = 0.0
    after_mb: float = 0.0

    @property
    def saved_mb(self) -> float:
        return max(0.0, self.before_mb - self.after_mb)


def trim_process_memory(
    pid: int,
    *,
    min_mb: float = 120.0,
    spawn_grace_sec: float = 15.0,
    cooldown_sec: float = 15.0,
    last_trim_map: Optional[Dict[int, float]] = None,
    skip_foreground: bool = True,
    force: bool = False,
) -> TrimResult:
    """Safely trim working set RAM via EmptyWorkingSet with client stability guards."""
    before_mb, _, created_ts = get_process_memory(pid)
    if before_mb <= 0:
        return TrimResult(pid=pid, trimmed=False, skipped_reason="Process exited or inaccessible")

    now = time.time()
    if not force:
        if created_ts > 0 and (now - created_ts) < spawn_grace_sec:
            return TrimResult(
                pid=pid,
                trimmed=False,
                skipped_reason=f"Grace ({int(spawn_grace_sec - (now - created_ts))}s)",
                before_mb=before_mb,
                after_mb=before_mb,
            )
        if last_trim_map is not None:
            prev = last_trim_map.get(pid, 0.0)
            if (now - prev) < cooldown_sec:
                return TrimResult(
                    pid=pid,
                    trimmed=False,
                    skipped_reason=f"Cooldown ({int(cooldown_sec - (now - prev))}s)",
                    before_mb=before_mb,
                    after_mb=before_mb,
                )
        if before_mb < min_mb:
            return TrimResult(
                pid=pid,
                trimmed=False,
                skipped_reason=f"Below {min_mb:.0f} MB",
                before_mb=before_mb,
                after_mb=before_mb,
            )
        if skip_foreground:
            fg_hwnd = user32.GetForegroundWindow()
            if fg_hwnd:
                fg_pid = wt.DWORD()
                user32.GetWindowThreadProcessId(fg_hwnd, ctypes.byref(fg_pid))
                if int(fg_pid.value) == pid:
                    return TrimResult(
                        pid=pid,
                        trimmed=False,
                        skipped_reason="Active window protected",
                        before_mb=before_mb,
                        after_mb=before_mb,
                    )

    h_proc = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA, False, pid)
    if not h_proc:
        h_proc = kernel32.OpenProcess(PROCESS_ALL_ACCESS, False, pid)
    if not h_proc:
        err = ctypes.get_last_error()
        reason = "Access denied (run as Admin)" if err == 5 else f"OpenProcess err {err}"
        return TrimResult(
            pid=pid,
            trimmed=False,
            skipped_reason=reason,
            before_mb=before_mb,
            after_mb=before_mb,
        )

    try:
        ok = bool(psapi.EmptyWorkingSet(h_proc))
    finally:
        kernel32.CloseHandle(h_proc)

    if not ok:
        err = ctypes.get_last_error()
        return TrimResult(
            pid=pid,
            trimmed=False,
            skipped_reason=f"EmptyWorkingSet err {err}",
            before_mb=before_mb,
            after_mb=before_mb,
        )

    if last_trim_map is not None:
        last_trim_map[pid] = now

    after_mb, _, _ = get_process_memory(pid)
    return TrimResult(
        pid=pid,
        trimmed=True,
        before_mb=before_mb,
        after_mb=after_mb if after_mb > 0 else before_mb,
    )


def close_client_process(pid: int, force_after_sec: float = 2.0) -> bool:
    """Gracefully close a Roblox client via WM_CLOSE, falling back to TerminateProcess."""
    if not is_pid_alive(pid):
        return True
    win_map = get_process_windows({pid})
    if pid in win_map:
        hwnd = win_map[pid][0]
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        deadline = time.time() + force_after_sec
        while time.time() < deadline:
            if not is_pid_alive(pid):
                return True
            time.sleep(0.15)

    h_proc = kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
    if not h_proc:
        return False
    try:
        return bool(kernel32.TerminateProcess(h_proc, 0))
    finally:
        kernel32.CloseHandle(h_proc)


# ---------------------------------------------------------------------------
# ROBLOX_singletonEvent / ROBLOX_singletonMutex Handle Closer
# ---------------------------------------------------------------------------

_CACHED_TYPE_INDICES: Dict[str, int] = {}


def _discover_object_type_indices() -> Dict[str, int]:
    """Discover exact runtime ObjectTypeIndex values for Event and Mutant handles."""
    if _CACHED_TYPE_INDICES:
        return _CACHED_TYPE_INDICES

    ev = kernel32.CreateEventW(None, True, False, None)
    mut = kernel32.CreateMutexW(None, False, None)
    try:
        h_self = kernel32.GetCurrentProcess()
        buf_size = 65536
        for _ in range(4):
            buf = (ctypes.c_ubyte * buf_size)()
            ret_len = wt.DWORD(0)
            status = ntdll.NtQueryInformationProcess(
                h_self, PROCESS_HANDLE_INFORMATION, buf, buf_size, ctypes.byref(ret_len)
            )
            if status == STATUS_INFO_LENGTH_MISMATCH:
                buf_size = max(buf_size * 2, ret_len.value + 4096)
                continue
            if status != STATUS_SUCCESS:
                return _CACHED_TYPE_INDICES
            count = ctypes.c_size_t.from_buffer(buf, 0).value
            base = ctypes.addressof(buf) + 2 * ctypes.sizeof(ctypes.c_size_t)
            step = ctypes.sizeof(PROCESS_HANDLE_TABLE_ENTRY_INFO)
            for idx in range(count):
                entry = PROCESS_HANDLE_TABLE_ENTRY_INFO.from_address(base + idx * step)
                if ev and entry.HandleValue == ev:
                    _CACHED_TYPE_INDICES["Event"] = int(entry.ObjectTypeIndex)
                elif mut and entry.HandleValue == mut:
                    _CACHED_TYPE_INDICES["Mutant"] = int(entry.ObjectTypeIndex)
            break
    finally:
        if ev:
            kernel32.CloseHandle(ev)
        if mut:
            kernel32.CloseHandle(mut)
    return _CACHED_TYPE_INDICES


def _query_handle_name(dup_handle: int) -> str:
    buf = (ctypes.c_ubyte * 2048)()
    ret_len = wt.DWORD(0)
    status = ntdll.NtQueryObject(
        wt.HANDLE(dup_handle), OBJECT_NAME_INFORMATION, buf, len(buf), ctypes.byref(ret_len)
    )
    if status != STATUS_SUCCESS:
        return ""
    u_str = UNICODE_STRING.from_buffer(buf)
    if not u_str.Buffer or u_str.Length <= 0:
        return ""
    try:
        return ctypes.wstring_at(u_str.Buffer, u_str.Length // 2)
    except Exception:
        return ""


def disable_roblox_singleton_events(pids: Optional[List[int]] = None) -> Tuple[int, List[str]]:
    """Close ROBLOX_singletonEvent & ROBLOX_singletonMutex handles in running Roblox clients."""
    target_pids = pids if pids is not None else list_processes_by_name("RobloxPlayerBeta.exe")
    if not target_pids:
        return 0, []

    type_map = _discover_object_type_indices()
    allowed_types = set(type_map.values())
    if not allowed_types:
        return 0, ["Could not discover Windows Event object type index."]

    h_self = kernel32.GetCurrentProcess()
    closed = 0
    logs: List[str] = []

    for pid in target_pids:
        h_proc = kernel32.OpenProcess(
            PROCESS_QUERY_INFORMATION | PROCESS_DUP_HANDLE, False, pid
        )
        if not h_proc:
            err = ctypes.get_last_error()
            if err == 5:
                logs.append(f"PID {pid}: Access denied (run as Admin if Roblox is elevated).")
            continue

        try:
            buf_size = 131072
            entries_buf = None
            for _ in range(5):
                buf = (ctypes.c_ubyte * buf_size)()
                ret_len = wt.DWORD(0)
                status = ntdll.NtQueryInformationProcess(
                    h_proc, PROCESS_HANDLE_INFORMATION, buf, buf_size, ctypes.byref(ret_len)
                )
                if status == STATUS_INFO_LENGTH_MISMATCH:
                    buf_size = max(buf_size * 2, ret_len.value + 8192)
                    continue
                if status == STATUS_SUCCESS:
                    entries_buf = buf
                break

            if entries_buf is None:
                continue

            count = ctypes.c_size_t.from_buffer(entries_buf, 0).value
            base = ctypes.addressof(entries_buf) + 2 * ctypes.sizeof(ctypes.c_size_t)
            step = ctypes.sizeof(PROCESS_HANDLE_TABLE_ENTRY_INFO)

            for idx in range(count):
                entry = PROCESS_HANDLE_TABLE_ENTRY_INFO.from_address(base + idx * step)
                if int(entry.ObjectTypeIndex) not in allowed_types:
                    continue

                dup = wt.HANDLE()
                if not kernel32.DuplicateHandle(
                    h_proc,
                    wt.HANDLE(entry.HandleValue),
                    h_self,
                    ctypes.byref(dup),
                    0,
                    False,
                    0,
                ):
                    continue

                try:
                    name = _query_handle_name(dup.value)
                finally:
                    kernel32.CloseHandle(dup)

                if not name:
                    continue

                lower_name = name.lower()
                if lower_name.endswith("\\roblox_singletonevent") or lower_name.endswith(
                    "\\roblox_singletonmutex"
                ):
                    close_dup = wt.HANDLE()
                    if kernel32.DuplicateHandle(
                        h_proc,
                        wt.HANDLE(entry.HandleValue),
                        h_self,
                        ctypes.byref(close_dup),
                        0,
                        False,
                        DUPLICATE_CLOSE_SOURCE,
                    ):
                        kernel32.CloseHandle(close_dup)
                        closed += 1
                        logs.append(f"PID {pid}: Closed {name}")
        finally:
            kernel32.CloseHandle(h_proc)

    return closed, logs


# ---------------------------------------------------------------------------
# Multi-Monitor & Single-Screen Arrangement (from Multi Roblox Tab Manager.ahk)
# ---------------------------------------------------------------------------

@dataclass
class MonitorInfo:
    index: int
    label: str
    work_area: Tuple[int, int, int, int]
    is_primary: bool


def enumerate_monitors() -> List[MonitorInfo]:
    """Return all connected monitors with their usable work areas."""
    monitors: List[MonitorInfo] = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(RECT), wt.LPARAM)
    def _cb(hmon: int, _hdc: int, _rect, _lp: int) -> bool:
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            w = mi.rcWork
            is_prim = bool(mi.dwFlags & MONITORINFOF_PRIMARY)
            idx = len(monitors) + 1
            res = f"{w.right - w.left}x{w.bottom - w.top}"
            tag = " Primary" if is_prim else ""
            monitors.append(
                MonitorInfo(
                    index=idx,
                    label=f"Monitor {idx} ({res}{tag})",
                    work_area=(w.left, w.top, w.right, w.bottom),
                    is_primary=is_prim,
                )
            )
        return True

    user32.EnumDisplayMonitors(None, None, _cb, 0)
    if not monitors:
        monitors.append(MonitorInfo(1, "Monitor 1 (1920x1040 Primary)", (0, 0, 1920, 1040), True))
    return monitors


def get_work_area(mode: str = "Primary Monitor") -> Tuple[int, int, int, int]:
    """Return (left, top, right, bottom) usable work area for the chosen target screen."""
    monitors = enumerate_monitors()

    if mode == "All Monitors":
        l = min(m.work_area[0] for m in monitors)
        t = min(m.work_area[1] for m in monitors)
        r = max(m.work_area[2] for m in monitors)
        b = max(m.work_area[3] for m in monitors)
        return l, t, r, b

    if mode.startswith("Monitor "):
        try:
            idx = int(mode.split()[1])
            for m in monitors:
                if m.index == idx:
                    return m.work_area
        except Exception:
            pass

    if mode == "Mouse Monitor":
        pt = POINT(0, 0)
        user32.GetCursorPos(ctypes.byref(pt))
        hmon = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            w = mi.rcWork
            return w.left, w.top, w.right, w.bottom

    for m in monitors:
        if m.is_primary:
            return m.work_area
    return monitors[0].work_area


def focus_window(hwnd: Optional[int]) -> bool:
    """Restore and bring a Roblox window to the foreground."""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    return bool(user32.SetForegroundWindow(hwnd))


def set_windows_state(hwnds: List[int], minimize: bool) -> int:
    """Minimize or restore a list of Roblox windows."""
    cmd = SW_MINIMIZE if minimize else SW_RESTORE
    count = 0
    for hwnd in hwnds:
        if hwnd and user32.IsWindow(hwnd):
            user32.ShowWindow(hwnd, cmd)
            count += 1
    return count


def arrange_roblox_windows(
    clients: List[ProcessInfo],
    *,
    layout_mode: str = "Auto Grid",
    monitor_mode: str = "Primary Monitor",
    win_w: int = 800,
    win_h: int = 600,
    scale_to_fit: bool = True,
    restore_minimized: bool = True,
    cascade_step: int = 36,
    offset_left: int = 0,
    offset_right: int = 0,
    offset_top: int = 0,
    offset_bottom: int = 0,
) -> int:
    """Arrange Roblox client windows cleanly onto one screen (or across monitors)."""
    active = [c for c in clients if c.hwnd and user32.IsWindow(c.hwnd)]
    if not restore_minimized:
        active = [c for c in active if c.window_state != "Minimized"]
    count = len(active)
    if count == 0:
        return 0

    raw_l, raw_t, raw_r, raw_b = get_work_area(monitor_mode)
    area_l = raw_l + offset_left
    area_t = raw_t + offset_top
    area_r = raw_r - offset_right
    area_b = raw_b - offset_bottom
    target_w = max(240, area_r - area_l)
    target_h = max(180, area_b - area_t)

    if layout_mode == "Cascade":
        w, h = win_w, win_h
        if scale_to_fit:
            w = max(240, min(w, target_w - (count - 1) * cascade_step))
            h = max(180, min(h, target_h - (count - 1) * cascade_step))
        for idx, client in enumerate(active):
            offset = idx * cascade_step
            px = area_l + offset
            py = area_t + offset
            if px + w > area_r:
                px = area_l + (offset % max(1, cascade_step * 3))
            if py + h > area_b:
                py = area_t + (offset % max(1, cascade_step * 3))
            user32.ShowWindow(client.hwnd, SW_RESTORE)
            user32.SetWindowPos(client.hwnd, 0, px, py, w, h, SWP_SHOWWINDOW)
        return count

    if layout_mode == "Horizontal Row":
        cols, rows = count, 1
    elif layout_mode == "Vertical Stack":
        cols, rows = 1, count
    else:
        cols = math.ceil(math.sqrt(count))
        rows = math.ceil(count / cols)

    w, h = win_w, win_h
    if scale_to_fit:
        # When fitting many clients (up to 20) on one screen, allow compact tiling down to 220x160
        w = max(220, min(w, target_w // cols))
        h = max(160, min(h, target_h // rows))

    h_gap = max(0, (target_w - (cols * w)) // (cols - 1)) if cols > 1 else 0
    v_gap = max(0, (target_h - (rows * h)) // (rows - 1)) if rows > 1 else 0

    for idx, client in enumerate(active):
        col = idx % cols
        row = idx // cols
        px = area_l + col * (w + h_gap)
        py = area_t + row * (h + v_gap)
        user32.ShowWindow(client.hwnd, SW_RESTORE)
        user32.SetWindowPos(client.hwnd, 0, px, py, w, h, SWP_SHOWWINDOW)
    return count


def send_escape_pulse(hwnd: int, count: int = 2, delay_sec: float = 0.08) -> None:
    """Send non-intrusive Escape key pulses for anti-idle maintenance."""
    if not hwnd or not user32.IsWindow(hwnd):
        return
    for _ in range(max(1, count)):
        user32.PostMessageW(hwnd, WM_KEYDOWN, VK_ESCAPE, 0x00010001)
        time.sleep(0.03)
        user32.PostMessageW(hwnd, WM_KEYUP, VK_ESCAPE, 0xC0010001)
        time.sleep(delay_sec)
