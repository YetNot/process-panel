"""The Panel service: the one entry point for the terminal and the web page."""

import time
from dataclasses import dataclass
from enum import Enum, auto

from process_panel.runs import Run, find_runs
from process_panel.system import System


class StopOutcome(Enum):
    PORTS_FREE = auto()
    PORTS_BUSY = auto()
    NO_RUN = auto()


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
        return self._stop(next((r for r in self.list_runs() if port in r.ports), None))

    def stop_by_pid(self, root_pid: int) -> StopResult:
        return self._stop(next((r for r in self.list_runs() if r.root_pid == root_pid), None))

    def _stop(self, run: Run | None) -> StopResult:
        if run is None:
            return StopResult(StopOutcome.NO_RUN)
        self._system.kill_tree(run.root_pid)
        busy = self._wait_for_free_ports(run.ports)
        if busy:
            return StopResult(StopOutcome.PORTS_BUSY, run, busy)
        return StopResult(StopOutcome.PORTS_FREE, run)

    def _wait_for_free_ports(self, ports: tuple[int, ...]) -> tuple[int, ...]:
        """Wait up to `stop_timeout` for `ports` to be free; return those still busy."""
        deadline = time.monotonic() + self._stop_timeout
        while True:
            listening = {port for proc in self._system.snapshot() for port in proc.ports}
            busy = tuple(port for port in ports if port in listening)
            if not busy or time.monotonic() >= deadline:
                return busy
            time.sleep(self._poll_interval)
