"""The narrow interface through which the Panel service sees Windows."""

from dataclasses import dataclass
from typing import Protocol


NODE_EXE = "node.exe"
"""Process name of Node.js on Windows, in lower case."""


@dataclass(frozen=True)
class ProcessInfo:
    """One process in a snapshot.

    `cmdline` and `cwd` may be empty when the adapter did not read them
    (it reads them for `node.exe` only) or could not (no access).
    """

    pid: int
    ppid: int | None
    name: str
    cmdline: tuple[str, ...]
    cwd: str | None
    started_at: float | None
    """Process start time, seconds since the epoch; None when it could not be read."""
    ports: frozenset[int]
    """TCP ports the process listens on."""
    accessible: bool = True
    """False when reading the process was denied (it runs as administrator): its
    unreadable fields are empty, and only an elevated `end_tree_elevated` can end it."""


class ElevationFailed(Exception):
    """Windows could not ask the user for administrator rights; the message says why, in the user's language."""


class System(Protocol):
    def snapshot(self) -> list[ProcessInfo]:
        """Every `node.exe`, every process listening on a TCP port, and their ancestors."""
        ...

    def is_project_folder(self, folder: str) -> bool:
        """Whether `folder` holds a `package.json`."""
        ...

    def end_tree(self, root_pid: int) -> None:
        """End the process `root_pid` and all its descendants. Never raises for a process that is gone."""
        ...

    def end_tree_elevated(self, root_pid: int) -> bool:
        """Like `end_tree`, with administrator rights: Windows asks the user for them (UAC).

        Returns False when the user refuses; raises `ElevationFailed` when Windows cannot ask.
        """
        ...
