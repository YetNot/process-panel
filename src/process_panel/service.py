"""The Panel service: the one entry point for the terminal and the web page."""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto

from process_panel.runs import Run, RunId, find_runs
from process_panel.system import ElevationFailed, System


class StopOutcome(Enum):
    STOPPED = auto()
    """The Run's processes are gone and its Run ports are free."""
    PORTS_BUSY = auto()
    """Ports of the Run are still held after the wait; its processes may still live."""
    STILL_RUNNING = auto()
    """The Run ports are free, but processes of the Run did not end."""
    NO_RUN = auto()
    ELEVATION_REFUSED = auto()
    """The Run runs as administrator and the user refused the administrator prompt; nothing was ended."""
    ELEVATION_FAILED = auto()
    """The Run runs as administrator and Windows could not ask for administrator rights; nothing was ended."""


@dataclass(frozen=True)
class StopResult:
    outcome: StopOutcome
    run: Run | None = None
    """The Run the Stop was made on, as it was just before the Stop."""
    busy_ports: tuple[int, ...] = ()
    error: str = ""
    """For ELEVATION_FAILED: why Windows could not ask for administrator rights."""


class RunStatus(Enum):
    RUNNING = auto()
    STOPPED = auto()
    """Stopped through this service instance, with its Run ports free."""


@dataclass(frozen=True)
class RunWithStatus:
    run: Run
    """For a stopped Run: the Run as it was just before the Stop, with its last known ports."""
    status: RunStatus


class PanelService:
    def __init__(self, system: System, *, stop_timeout: float = 5.0, poll_interval: float = 0.2) -> None:
        self._system = system
        self._stop_timeout = stop_timeout
        self._poll_interval = poll_interval
        self._stopped: dict[RunId, Run] = {}
        """Runs stopped through this instance, by identity."""
        self._stopped_lock = threading.Lock()

    def list_runs(self) -> list[Run]:
        return find_runs(self._system.snapshot(), self._system.is_project_folder)

    def list_runs_with_status(self) -> list[RunWithStatus]:
        """Live Runs as running, then Runs stopped through this instance as stopped.

        A live Run always shows as running, even when its identity matches a
        stopped one (possible only when start times are unreadable).
        """
        live = self.list_runs()
        live_ids = {run.id for run in live}
        with self._stopped_lock:
            stopped = [run for key, run in self._stopped.items() if key not in live_ids]
        return [RunWithStatus(run, RunStatus.RUNNING) for run in live] + [
            RunWithStatus(run, RunStatus.STOPPED) for run in stopped
        ]

    def stop_by_port(self, port: int) -> StopResult:
        return self._remember(self._stop(lambda run: port in run.ports))

    def stop_by_pid(self, root_pid: int) -> StopResult:
        return self._remember(self._stop(lambda run: run.root_pid == root_pid))

    def stop_run(self, run_id: RunId) -> StopResult:
        """Stop the Run with this identity; NO_RUN when its root PID now belongs to another process."""
        return self._remember(self._stop(lambda run: run.id == run_id))

    def _remember(self, result: StopResult) -> StopResult:
        if result.outcome is StopOutcome.STOPPED and result.run is not None:
            with self._stopped_lock:
                self._stopped[result.run.id] = result.run
        return result

    def _stop(self, matches: Callable[[Run], bool]) -> StopResult:
        run = next((r for r in self.list_runs() if matches(r)), None)
        if run is None:
            return StopResult(StopOutcome.NO_RUN)
        if run.accessible:
            self._system.end_tree(run.root_pid)
        else:
            try:
                if not self._system.end_tree_elevated(run.root_pid):
                    return StopResult(StopOutcome.ELEVATION_REFUSED, run)
            except ElevationFailed as error:
                return StopResult(StopOutcome.ELEVATION_FAILED, run, error=str(error))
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
        return StopResult(StopOutcome.STOPPED, run)

