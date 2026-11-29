"""Run statuses: the Panel service remembers Runs stopped through it (spec #1, issue #3)."""

from types import EllipsisType

import pytest

from fake_system import NODE, NPM_CLI, FakeSystem
from process_panel.runs import RunId
from process_panel.service import PanelService, RunStatus, StopOutcome


@pytest.fixture
def system() -> FakeSystem:
    return FakeSystem()


def make_service(system: FakeSystem) -> PanelService:
    return PanelService(system, stop_timeout=0)


def dev_run(system: FakeSystem, port: int = 5173) -> tuple[int, int]:
    """`npm run dev` in shop with vite on `port`; returns (root, vite)."""
    system.add_project(r"C:\dev\shop")
    npm = system.npm("run", "dev", cwd=r"C:\dev\shop", parent=system.terminal())
    vite = system.node("vite.js", parent=npm, ports=(port,))
    return npm, vite


def npm_with_pid(system: FakeSystem, pid: int, *args: str, started_at: float | None | EllipsisType = ...) -> int:
    """A new npm process in shop that Windows gave the PID `pid`."""
    return system.spawn(
        "node.exe",
        pid=pid,
        parent=system.terminal(),
        cmdline=(NODE, NPM_CLI, *args),
        cwd=r"C:\dev\shop",
        started_at=started_at,
    )


def test_live_runs_are_listed_as_running(system: FakeSystem) -> None:
    npm, _ = dev_run(system)

    [listed] = make_service(system).list_runs_with_status()

    assert (listed.run.root_pid, listed.run.ports, listed.status) == (npm, (5173,), RunStatus.RUNNING)


def test_run_stopped_through_the_service_stays_listed_as_stopped_with_its_last_ports(system: FakeSystem) -> None:
    npm, _ = dev_run(system)
    service = make_service(system)
    service.stop_by_port(5173)

    for _ in range(2):  # the page refreshes: the status holds
        [listed] = service.list_runs_with_status()
        assert (listed.run.root_pid, listed.run.ports, listed.status) == (npm, (5173,), RunStatus.STOPPED)


def test_run_whose_ports_stay_busy_after_the_stop_is_not_listed_as_stopped(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\shop")
    npm = system.npm("run", "dev", cwd=r"C:\dev\shop", parent=system.terminal(), ports=(5173,))
    system.make_never_end(npm)
    service = make_service(system)

    assert service.stop_by_port(5173).outcome is StopOutcome.PORTS_BUSY
    [listed] = service.list_runs_with_status()
    assert (listed.run.root_pid, listed.status) == (npm, RunStatus.RUNNING)


def test_run_whose_processes_survive_the_stop_is_not_listed_as_stopped(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\lib")
    npm = system.npm("run", "watch", cwd=r"C:\dev\lib", parent=system.terminal())
    system.make_never_end(npm)
    service = make_service(system)

    assert service.stop_by_pid(npm).outcome is StopOutcome.STILL_RUNNING
    [listed] = service.list_runs_with_status()
    assert (listed.run.root_pid, listed.status) == (npm, RunStatus.RUNNING)


def test_new_process_with_the_pid_of_a_stopped_run_root_is_a_running_run(system: FakeSystem) -> None:
    npm, _ = dev_run(system)
    service = make_service(system)
    service.stop_by_pid(npm)

    npm_with_pid(system, npm, "run", "preview")

    listed = service.list_runs_with_status()
    assert {(r.run.root_pid, r.run.script, r.status) for r in listed} == {
        (npm, "preview", RunStatus.RUNNING),
        (npm, "dev", RunStatus.STOPPED),
    }


def test_new_process_with_the_pid_of_a_stopped_run_root_and_no_readable_start_time_is_running(
    system: FakeSystem,
) -> None:
    # Without start times the two cannot be told apart; the live process is evidently running.
    system.add_project(r"C:\dev\shop")
    npm = system.npm("run", "dev", cwd=r"C:\dev\shop", parent=system.terminal(), started_at=None)
    service = make_service(system)
    service.stop_by_pid(npm)

    npm_with_pid(system, npm, "run", "dev", started_at=None)

    [listed] = service.list_runs_with_status()
    assert (listed.run.root_pid, listed.status) == (npm, RunStatus.RUNNING)


def test_another_service_instance_does_not_know_the_stopped_run(system: FakeSystem) -> None:
    # `panel web` restarted, or the terminal `panel`: a new instance remembers nothing.
    npm, _ = dev_run(system)
    make_service(system).stop_by_pid(npm)

    assert make_service(system).list_runs_with_status() == []


def test_stop_that_found_no_run_is_not_remembered(system: FakeSystem) -> None:
    service = make_service(system)

    assert service.stop_by_port(5173).outcome is StopOutcome.NO_RUN
    assert service.list_runs_with_status() == []


def test_run_that_ended_on_its_own_leaves_the_list_rather_than_showing_stopped(system: FakeSystem) -> None:
    npm, vite = dev_run(system)
    service = make_service(system)
    assert len(service.list_runs_with_status()) == 1

    system.exit(vite)
    system.exit(npm)

    assert service.list_runs_with_status() == []


def test_stop_of_a_run_by_its_identity_ends_it(system: FakeSystem) -> None:
    npm, vite = dev_run(system)
    service = make_service(system)
    [run] = service.list_runs()

    result = service.stop_run(run.id)

    assert result.outcome is StopOutcome.STOPPED
    assert not system.is_alive(npm) and not system.is_alive(vite)


def test_stop_by_identity_leaves_alone_a_new_run_that_reused_the_root_pid(system: FakeSystem) -> None:
    # The page showed a Run; before the click it ended, and Windows gave its PID to a new npm script.
    npm, _ = dev_run(system)
    service = make_service(system)
    [shown] = service.list_runs()
    system.exit(npm)
    reused = npm_with_pid(system, npm, "run", "preview")

    result = service.stop_run(RunId(root_pid=npm, started_at=shown.started_at))

    assert result.outcome is StopOutcome.NO_RUN
    assert system.is_alive(reused)
