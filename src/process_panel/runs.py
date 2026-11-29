"""Domain core: builds Runs from a process snapshot. No system calls."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import PureWindowsPath

from process_panel.system import ProcessInfo


@dataclass(frozen=True)
class Run:
    root_pid: int
    project_name: str | None
    project_path: str | None
    script: str | None
    ports: tuple[int, ...]
    started_at: float
    """Start time of the root process, seconds since the epoch."""


def find_runs(snapshot: Iterable[ProcessInfo], is_project_folder: Callable[[str], bool]) -> list[Run]:
    procs = {p.pid: p for p in snapshot}
    runs = []
    for proc in procs.values():
        if _is_npm(proc) and not _has_npm_ancestor(proc, procs):
            runs.append(_build_run(proc, procs, is_project_folder))
    return runs


def _is_npm(proc: ProcessInfo) -> bool:
    """Recognised by `npm-cli.js`, not by the node path, so volta and fnm shims work too."""
    return any(_is_npm_cli(arg) for arg in proc.cmdline)


def _is_npm_cli(arg: str) -> bool:
    return PureWindowsPath(arg).name.lower() == "npm-cli.js"


def _parent(proc: ProcessInfo, procs: dict[int, ProcessInfo]) -> ProcessInfo | None:
    """The live parent of `proc`.

    Windows keeps a dead parent's PID in `ppid` and may give that PID to a new
    process. A "parent" that started after `proc` is such a stranger, not a parent.
    """
    parent = procs.get(proc.ppid) if proc.ppid is not None else None
    if parent is None or parent.pid == proc.pid or parent.started_at > proc.started_at:
        return None
    return parent


def _has_npm_ancestor(proc: ProcessInfo, procs: dict[int, ProcessInfo]) -> bool:
    seen = {proc.pid}
    parent = _parent(proc, procs)
    while parent is not None and parent.pid not in seen:
        if _is_npm(parent):
            return True
        seen.add(parent.pid)
        parent = _parent(parent, procs)
    return False


def _tree(root: ProcessInfo, procs: dict[int, ProcessInfo]) -> list[ProcessInfo]:
    """`root` and all its descendants."""
    children: dict[int, list[ProcessInfo]] = {}
    for proc in procs.values():
        parent = _parent(proc, procs)
        if parent is not None:
            children.setdefault(parent.pid, []).append(proc)
    tree = [root]
    for proc in tree:
        tree += children.get(proc.pid, [])
    return tree


def _build_run(root: ProcessInfo, procs: dict[int, ProcessInfo], is_project_folder: Callable[[str], bool]) -> Run:
    project = _find_project(root.cwd, is_project_folder)
    ports = sorted({port for p in _tree(root, procs) for port in p.ports})
    return Run(
        root_pid=root.pid,
        project_name=project.name if project else None,
        project_path=str(project) if project else None,
        script=_script(root.cmdline),
        ports=tuple(ports),
        started_at=root.started_at,
    )


def _find_project(cwd: str | None, is_project_folder: Callable[[str], bool]) -> PureWindowsPath | None:
    if not cwd:
        return None
    folder = PureWindowsPath(cwd)
    for candidate in (folder, *folder.parents):
        if is_project_folder(str(candidate)):
            return candidate
    return None


def _script(cmdline: tuple[str, ...]) -> str | None:
    """The argument after `run` / `run-script`; for a shorthand such as `npm start`, the command itself."""
    after_cli = cmdline[[_is_npm_cli(arg) for arg in cmdline].index(True) + 1 :]
    words = [arg for arg in after_cli if not arg.startswith("-")]
    if not words:
        return None
    if words[0] in ("run", "run-script"):
        return words[1] if len(words) > 1 else None
    return words[0]
