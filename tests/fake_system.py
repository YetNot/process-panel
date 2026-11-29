"""An in-memory process table that stands in for Windows in service tests."""

from pathlib import PureWindowsPath
from types import EllipsisType

from process_panel.system import ProcessInfo

NODE = r"C:\Program Files\nodejs\node.exe"
NPM_CLI = r"C:\Program Files\nodejs\node_modules\npm\bin\npm-cli.js"


class FakeSystem:
    def __init__(self) -> None:
        self._procs: dict[int, ProcessInfo] = {}
        self._projects: set[str] = set()
        self._unkillable: set[int] = set()
        self._slow_to_exit: dict[int, int] = {}
        """pid -> how many snapshots it stays in after being killed."""
        self._dying: dict[int, int] = {}
        self._next_pid = 1000
        self._clock = 1_700_000_000.0

    # --- building the table -------------------------------------------------

    def add_project(self, folder: str) -> None:
        self._projects.add(_folder_key(folder))

    def spawn(
        self,
        name: str,
        *,
        parent: int | None = None,
        cmdline: tuple[str, ...] = (),
        cwd: str | None = None,
        ports: tuple[int, ...] = (),
        pid: int | None = None,
        started_at: float | None | EllipsisType = ...,
    ) -> int:
        """Add a process. `started_at` defaults to a fresh, later time; None means unreadable."""
        if pid is None:
            pid = self._next_pid
            self._next_pid += 4
        if started_at is ...:
            self._clock += 1
            started_at = self._clock
        self._procs[pid] = ProcessInfo(
            pid=pid,
            ppid=parent,
            name=name,
            cmdline=cmdline,
            cwd=cwd,
            started_at=started_at,
            ports=frozenset(ports),
        )
        return pid

    def terminal(self, cwd: str = r"C:\Users\dev") -> int:
        return self.spawn("pwsh.exe", cmdline=("pwsh.exe",), cwd=cwd)

    def npm(
        self,
        *args: str,
        cwd: str,
        parent: int,
        node: str = NODE,
        npm_cli: str = NPM_CLI,
        ports: tuple[int, ...] = (),
    ) -> int:
        """An npm process, as `npm.cmd` / `npm.ps1` start it: `node npm-cli.js <args>`."""
        return self.spawn("node.exe", parent=parent, cmdline=(node, npm_cli, *args), cwd=cwd, ports=ports)

    def node(
        self,
        *args: str,
        parent: int,
        cwd: str | None = None,
        ports: tuple[int, ...] = (),
        started_at: float | None | EllipsisType = ...,
    ) -> int:
        return self.spawn("node.exe", parent=parent, cmdline=(NODE, *args), cwd=cwd, ports=ports, started_at=started_at)

    def exit(self, pid: int) -> None:
        """The process ends on its own."""
        del self._procs[pid]

    def make_unkillable(self, pid: int) -> None:
        self._unkillable.add(pid)

    def make_slow_to_exit(self, pid: int, snapshots: int) -> None:
        """Once killed, the process stays in the next `snapshots` snapshots, then is gone."""
        self._slow_to_exit[pid] = snapshots

    def is_alive(self, pid: int) -> bool:
        return pid in self._procs

    # --- System -------------------------------------------------------------

    def snapshot(self) -> list[ProcessInfo]:
        result = list(self._procs.values())
        for pid in list(self._dying):
            self._dying[pid] -= 1
            if self._dying[pid] == 0:
                del self._dying[pid]
                del self._procs[pid]
        return result

    def is_project_folder(self, folder: str) -> bool:
        return _folder_key(folder) in self._projects

    def end_tree(self, root_pid: int) -> None:
        if root_pid not in self._procs:
            return
        tree = [root_pid]
        for pid in tree:
            tree += [p.pid for p in self._procs.values() if p.ppid == pid and p.pid not in tree]
        for pid in tree:
            if pid in self._slow_to_exit:
                self._dying[pid] = self._slow_to_exit.pop(pid)
            elif pid not in self._unkillable:
                del self._procs[pid]


def _folder_key(folder: str) -> str:
    return str(PureWindowsPath(folder)).lower()
