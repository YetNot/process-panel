"""Domain core: builds Runs from a process snapshot. No system calls."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import PureWindowsPath

from process_panel.system import ProcessInfo

SHORTHAND_SCRIPTS = {"start": "start", "stop": "stop", "restart": "restart", "test": "test", "t": "test", "tst": "test"}
"""npm commands that run a script directly, and the script each runs: `npm t` runs `test`."""

FLAGS_WITH_VALUE = frozenset({"--prefix", "-C", "--workspace", "-w", "--userconfig", "--cache", "--loglevel", "--script-shell"})
"""npm flags whose value comes as the next argument (`--prefix web`), so it is not a command or script."""


@dataclass(frozen=True)
class Project:
    name: str
    """The Project's folder name."""
    path: str


@dataclass(frozen=True)
class Run:
    root_pid: int
    project: Project | None
    script: str | None
    ports: tuple[int, ...]
    started_at: float | None
    """Start time of the root process, seconds since the epoch; None when it could not be read."""
    processes: frozenset[tuple[int, float | None]] = field(repr=False)
    """(PID, start time) of every process in the Run's tree, to tell whether a Stop ended them."""


def find_runs(snapshot: Iterable[ProcessInfo], is_project_folder: Callable[[str], bool]) -> list[Run]:
    procs = {p.pid: p for p in snapshot}
    children = _children(procs)
    return [
        _build_run(proc, children, is_project_folder)
        for proc in procs.values()
        if _is_npm(proc) and not _has_npm_ancestor(proc, procs)
    ]


def _is_npm(proc: ProcessInfo) -> bool:
    """Recognised by `npm-cli.js`, not by the node path, so volta and fnm shims work too."""
    return any(_is_npm_cli(arg) for arg in proc.cmdline)


def _is_npm_cli(arg: str) -> bool:
    return PureWindowsPath(arg).name.lower() == "npm-cli.js"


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


def _has_npm_ancestor(proc: ProcessInfo, procs: dict[int, ProcessInfo]) -> bool:
    seen = {proc.pid}
    parent = _parent(proc, procs)
    while parent is not None and parent.pid not in seen:
        if _is_npm(parent):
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
    root: ProcessInfo, children: dict[int, list[ProcessInfo]], is_project_folder: Callable[[str], bool]
) -> Run:
    tree = _tree(root, children)
    return Run(
        root_pid=root.pid,
        project=_find_project(root.cwd, is_project_folder),
        script=_script(root.cmdline),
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


def _script(cmdline: tuple[str, ...]) -> str | None:
    """The argument after `run` / `run-script`; for a shorthand such as `npm start`, the command itself."""
    npm_args = cmdline[[_is_npm_cli(arg) for arg in cmdline].index(True) + 1 :]
    if "--" in npm_args:
        npm_args = npm_args[: npm_args.index("--")]
    words = _words(npm_args)
    # A flag with a value this module does not know leaves the value among the words,
    # so look for the command instead of taking the first word.
    for i, word in enumerate(words):
        if word in ("run", "run-script"):
            return words[i + 1] if i + 1 < len(words) else None
    for word in words:
        if word in SHORTHAND_SCRIPTS:
            return SHORTHAND_SCRIPTS[word]
    return words[0] if words else None


def _words(npm_args: tuple[str, ...]) -> list[str]:
    """npm arguments without flags and without the values of `FLAGS_WITH_VALUE`."""
    words = []
    skip_value = False
    for arg in npm_args:
        if skip_value:
            skip_value = False
        elif arg in FLAGS_WITH_VALUE:
            skip_value = True
        elif not arg.startswith("-"):
            words.append(arg)
    return words
