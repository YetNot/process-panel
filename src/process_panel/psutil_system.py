"""The real system adapter, on psutil.

On Windows, psutil's `ppid()` takes a snapshot of every process on each call
(~4 ms), so asking it for every process costs about a second (ADR-0003). The
snapshot therefore asks for parents only of the processes that matter: every
`node.exe`, every process listening on a TCP port, and their ancestors.
"""

import os
from collections.abc import Callable

import psutil

from process_panel.system import ProcessInfo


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


def _listening_ports() -> dict[int, frozenset[int]]:
    ports: dict[int, set[int]] = {}
    for conn in psutil.net_connections(kind="tcp"):
        if conn.status == psutil.CONN_LISTEN and conn.pid and conn.laddr:
            ports.setdefault(conn.pid, set()).add(conn.laddr.port)
    return {pid: frozenset(p) for pid, p in ports.items()}


def _is_node(proc: psutil.Process) -> bool:
    return (proc.info["name"] or "").lower() == "node.exe"


def _read_process(proc: psutil.Process, ports: frozenset[int]) -> ProcessInfo | None:
    """Read one process; command line and working directory for `node.exe` only."""
    try:
        ppid = proc.ppid()
        started_at: float | None = _ignore_access_denied(proc.create_time, None)
        cmdline: tuple[str, ...] = ()
        cwd = None
        if _is_node(proc):
            cmdline = tuple(_ignore_access_denied(proc.cmdline, []))
            cwd = _ignore_access_denied(proc.cwd, None)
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
    )


def _ignore_access_denied[T](read: Callable[[], T], default: T) -> T:
    try:
        return read()
    except psutil.AccessDenied:
        return default
