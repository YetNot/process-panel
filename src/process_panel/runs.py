"""Domain core: builds Runs from a process snapshot. No system calls."""

from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field
from pathlib import PureWindowsPath

from process_panel.npm_cli import script_of
from process_panel.system import ProcessInfo


@dataclass(frozen=True)
class Project:
    name: str
    """The Project's folder name."""
    path: str


@dataclass(frozen=True)
class Run:
    root_pid: int
    project: Project | None
    script: str
    ports: tuple[int, ...]
    started_at: float | None
    """Start time of the root process, seconds since the epoch; None when it could not be read."""
    processes: frozenset[tuple[int, float | None]] = field(repr=False)
    """(PID, start time) of every process in the Run's tree, to tell whether a Stop ended them."""


def find_runs(snapshot: Iterable[ProcessInfo], is_project_folder: Callable[[str], bool]) -> list[Run]:
    """A Run is rooted at each npm-script process that has no npm-script ancestor.

    An npm process that runs no script (`npm install`, `npm exec`) is not a Run,
    but a script it starts can be.
    """
    procs = {p.pid: p for p in snapshot}
    scripts = {pid: script for pid, p in procs.items() if (script := script_of(p.cmdline)) is not None}
    children = _children(procs)
    return [
        _build_run(procs[pid], script, children, is_project_folder)
        for pid, script in scripts.items()
        if not _has_ancestor_in(procs[pid], scripts.keys(), procs)
    ]


def _parent(proc: ProcessInfo, procs: dict[int, ProcessInfo]) -> ProcessInfo | None:
    """The live parent of `proc`.

    Windows keeps a dead parent's PID in `ppid` and may give that PID to a new
    process. A "parent" that started after `proc` is such a stranger, not a parent.
    When either start time is unknown, `ppid` is trusted.
    """
    parent = procs.get(proc.ppid) if proc.ppid is not None else None
    if parent is None or parent.pid == proc.pid:
        return None
    if parent.started_at is not None and proc.started_at is not None and parent.started_at > proc.started_at:
        return None
    return parent


def _has_ancestor_in(proc: ProcessInfo, pids: Collection[int], procs: dict[int, ProcessInfo]) -> bool:
    seen = {proc.pid}
    parent = _parent(proc, procs)
    while parent is not None and parent.pid not in seen:
        if parent.pid in pids:
            return True
        seen.add(parent.pid)
        parent = _parent(parent, procs)
    return False


def _children(procs: dict[int, ProcessInfo]) -> dict[int, list[ProcessInfo]]:
    children: dict[int, list[ProcessInfo]] = {}
    for proc in procs.values():
        parent = _parent(proc, procs)
        if parent is not None:
            children.setdefault(parent.pid, []).append(proc)
    return children


def _tree(root: ProcessInfo, children: dict[int, list[ProcessInfo]]) -> list[ProcessInfo]:
    """`root` and all its descendants."""
    tree = [root]
    seen = {root.pid}
    for proc in tree:
        for child in children.get(proc.pid, []):
            if child.pid not in seen:
                seen.add(child.pid)
                tree.append(child)
    return tree


def _build_run(
    root: ProcessInfo,
    script: str,
    children: dict[int, list[ProcessInfo]],
    is_project_folder: Callable[[str], bool],
) -> Run:
    tree = _tree(root, children)
    return Run(
        root_pid=root.pid,
        project=_find_project(root.cwd, is_project_folder),
        script=script,
        ports=tuple(sorted({port for p in tree for port in p.ports})),
        started_at=root.started_at,
        processes=frozenset((p.pid, p.started_at) for p in tree),
    )


def _find_project(cwd: str | None, is_project_folder: Callable[[str], bool]) -> Project | None:
    """The nearest folder with a `package.json`, from the root's working directory upwards."""
    if not cwd:
        return None
    folder = PureWindowsPath(cwd)
    for candidate in (folder, *folder.parents):
        if is_project_folder(str(candidate)):
            return Project(name=candidate.name, path=str(candidate))
    return None
