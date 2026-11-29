"""The real system adapter, on psutil.

On Windows, psutil's `ppid()` takes a snapshot of every process on each call
(~4 ms), so asking it for every process costs about a second (ADR-0003). The
snapshot therefore asks for parents only of the processes that matter: every
`node.exe`, every process listening on a TCP port, and their ancestors.

A process started as administrator denies a non-administrator Panel its working
folder (and sometimes its command line) and the right to end it. Such a
`node.exe` is marked inaccessible, and its tree is ended by `taskkill` run with
administrator rights, which makes Windows ask the user (UAC).
"""

import ctypes
import os
from collections.abc import Callable
from ctypes import wintypes

import psutil

from process_panel.system import NODE_EXE, ElevationFailed, ProcessInfo


class PsutilSystem:
    def snapshot(self) -> list[ProcessInfo]:
        ports = _listening_ports()
        procs = {p.pid: p for p in psutil.process_iter(["name"])}
        wanted = [pid for pid, p in procs.items() if _is_node(p)] + list(ports)
        result: dict[int, ProcessInfo] = {}
        while wanted:
            pid = wanted.pop()
            if pid in result or pid not in procs:
                continue
            info = _read_process(procs[pid], ports.get(pid, frozenset()))
            if info is None:
                continue
            result[pid] = info
            if info.ppid:
                wanted.append(info.ppid)
        return list(result.values())

    def is_project_folder(self, folder: str) -> bool:
        return os.path.isfile(os.path.join(folder, "package.json"))

    def end_tree(self, root_pid: int) -> None:
        try:
            root = psutil.Process(root_pid)
            tree = [root, *root.children(recursive=True)]
        except psutil.NoSuchProcess:
            return
        except psutil.AccessDenied:
            tree = [root]  # the service's check after the Stop reports whatever is left
        for proc in tree:
            try:
                proc.kill()
            except psutil.NoSuchProcess:
                pass
            except psutil.AccessDenied:
                pass  # the service's check after the Stop reports whatever is left
        psutil.wait_procs(tree, timeout=3)

    def end_tree_elevated(self, root_pid: int) -> bool:
        """Run `taskkill /T /F` through the `runas` verb: Windows asks for administrator rights."""
        try:
            return _taskkill_elevated(root_pid)
        except OSError as error:
            raise ElevationFailed(error.strerror or str(error)) from error


def _taskkill_elevated(root_pid: int) -> bool:
    """False when the user refuses the administrator prompt; OSError when Windows cannot show it."""
    info = _ShellExecuteInfo(
        cbSize=ctypes.sizeof(_ShellExecuteInfo),
        fMask=_SEE_MASK_NOCLOSEPROCESS | _SEE_MASK_NOASYNC | _SEE_MASK_FLAG_NO_UI,
        lpVerb="runas",
        lpFile=_system_tool("taskkill.exe"),
        lpParameters=f"/PID {int(root_pid)} /T /F",
        nShow=_SW_HIDE,
    )
    # ShellExecuteExW wants COM on the calling thread; `panel web` calls it from a worker thread.
    com = _ole32.CoInitializeEx(None, _COINIT_APARTMENTTHREADED | _COINIT_DISABLE_OLE1DDE)
    try:
        started = _shell32.ShellExecuteExW(ctypes.byref(info))
        error = ctypes.get_last_error()
    finally:
        if com >= 0:  # S_OK or S_FALSE: balance it; RPC_E_CHANGED_MODE leaves COM as it was
            _ole32.CoUninitialize()
    if not started:
        if error == _ERROR_CANCELLED:
            return False
        raise ctypes.WinError(error)
    if info.hProcess:
        _kernel32.WaitForSingleObject(info.hProcess, _TASKKILL_TIMEOUT_MS)
        _kernel32.CloseHandle(info.hProcess)
    return True


_SEE_MASK_NOCLOSEPROCESS = 0x00000040
_SEE_MASK_NOASYNC = 0x00000100
_SEE_MASK_FLAG_NO_UI = 0x00000400
_SW_HIDE = 0
_ERROR_CANCELLED = 1223
"""ShellExecuteExW fails with it when the user answers «No» to the UAC prompt."""
_TASKKILL_TIMEOUT_MS = 10_000
_COINIT_APARTMENTTHREADED = 0x2
_COINIT_DISABLE_OLE1DDE = 0x4


class _ShellExecuteInfo(ctypes.Structure):
    """SHELLEXECUTEINFOW."""

    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("fMask", wintypes.ULONG),
        ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR),
        ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR),
        ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", wintypes.HINSTANCE),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", wintypes.LPCWSTR),
        ("hkeyClass", wintypes.HKEY),
        ("dwHotKey", wintypes.DWORD),
        ("hIconOrMonitor", wintypes.HANDLE),
        ("hProcess", wintypes.HANDLE),
    ]


_shell32 = ctypes.WinDLL("shell32", use_last_error=True)
_shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(_ShellExecuteInfo)]
_shell32.ShellExecuteExW.restype = wintypes.BOOL
_ole32 = ctypes.WinDLL("ole32")
_ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
_ole32.CoInitializeEx.restype = ctypes.c_long
_ole32.CoUninitialize.argtypes = []
_ole32.CoUninitialize.restype = None
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_kernel32.WaitForSingleObject.restype = wintypes.DWORD
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL
_kernel32.GetSystemDirectoryW.argtypes = [wintypes.LPWSTR, wintypes.UINT]
_kernel32.GetSystemDirectoryW.restype = wintypes.UINT


def _system_tool(name: str) -> str:
    """Full path in System32: a tool run as administrator must not be looked up on PATH."""
    buffer = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
    if not _kernel32.GetSystemDirectoryW(buffer, len(buffer)):
        raise ctypes.WinError(ctypes.get_last_error())
    return os.path.join(buffer.value, name)


def _listening_ports() -> dict[int, frozenset[int]]:
    ports: dict[int, set[int]] = {}
    for conn in psutil.net_connections(kind="tcp"):
        if conn.status == psutil.CONN_LISTEN and conn.pid and conn.laddr:
            ports.setdefault(conn.pid, set()).add(conn.laddr.port)
    return {pid: frozenset(p) for pid, p in ports.items()}


def _is_node(proc: psutil.Process) -> bool:
    return (proc.info["name"] or "").lower() == NODE_EXE


def _read_process(proc: psutil.Process, ports: frozenset[int]) -> ProcessInfo | None:
    """Read one process; command line and working directory for `node.exe` only.

    A `node.exe` whose command line or working directory is denied is inaccessible.
    """
    try:
        ppid = proc.ppid()
        started_at: float | None = _read_unless_denied(proc.create_time, None)[0]
        cmdline: tuple[str, ...] = ()
        cwd = None
        accessible = True
        if _is_node(proc):
            args, cmdline_denied = _read_unless_denied(proc.cmdline, list[str]())
            cmdline = tuple(args)
            cwd, cwd_denied = _read_unless_denied(proc.cwd, None)
            accessible = not cmdline_denied and not cwd_denied
    except psutil.NoSuchProcess:
        return None
    return ProcessInfo(
        pid=proc.pid,
        ppid=ppid or None,
        name=proc.info["name"] or "",
        cmdline=cmdline,
        cwd=cwd,
        started_at=started_at,
        ports=ports,
        accessible=accessible,
    )


def _read_unless_denied[T](read: Callable[[], T], default: T) -> tuple[T, bool]:
    """The value read, or `default`; and whether access was denied."""
    try:
        return read(), False
    except psutil.AccessDenied:
        return default, True
