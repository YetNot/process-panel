"""The Panel service: the one entry point for the terminal and the web page."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto

from process_panel.runs import Run, find_runs
from process_panel.system import System


class StopOutcome(Enum):
    PORTS_FREE = auto()
    """The Run's processes are gone and its Run ports are free."""
    PORTS_BUSY = auto()
    STILL_RUNNING = auto()
    """The Run ports are free, but processes of the Run did not end."""
    NO_RUN = auto()
    ELEVATION_REFUSED = auto()
    """The Run runs as administrator and the user refused the administrator prompt; nothing was ended."""


@dataclass(frozen=True)
class StopResult:
    outcome: StopOutcome
    run: Run | None = None
    """The Run the Stop was made on, as it was just before the Stop."""
    busy_ports: tuple[int, ...] = ()


class PanelService:
    def __init__(self, system: System, *, stop_timeout: float = 5.0, poll_interval: float = 0.2) -> None:
        self._system = system
        self._stop_timeout = stop_timeout
        self._poll_interval = poll_interval

    def list_runs(self) -> list[Run]:
        return find_runs(self._system.snapshot(), self._system.is_project_folder)

    def stop_by_port(self, port: int) -> StopResult:
        return self._stop(lambda run: port in run.ports)

    def stop_by_pid(self, root_pid: int) -> StopResult:
        return self._stop(lambda run: run.root_pid == root_pid)

    def _stop(self, matches: Callable[[Run], bool]) -> StopResult:
        run = next((r for r in self.list_runs() if matches(r)), None)
        if run is None:
            return StopResult(StopOutcome.NO_RUN)
        if run.accessible:
            self._system.end_tree(run.root_pid)
        elif not self._system.end_tree_elevated(run.root_pid):
            return StopResult(StopOutcome.ELEVATION_REFUSED, run)
        return self._wait_until_ended(run)

    def _wait_until_ended(self, run: Run) -> StopResult:
        """Wait up to `stop_timeout` for the Run's processes to end and its ports to be free."""
        deadline = time.monotonic() + self._stop_timeout
        while True:
            snapshot = self._system.snapshot()
            listening = {port for proc in snapshot for port in proc.ports}
            busy = tuple(port for port in run.ports if port in listening)
            alive = any((proc.pid, proc.started_at) in run.processes for proc in snapshot)
            if (not busy and not alive) or time.monotonic() >= deadline:
                break
            time.sleep(self._poll_interval)
        if busy:
            return StopResult(StopOutcome.PORTS_BUSY, run, busy)
        if alive:
            return StopResult(StopOutcome.STILL_RUNNING, run)
        return StopResult(StopOutcome.PORTS_FREE, run)
