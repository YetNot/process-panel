"""The Panel service, tested through its interface on a fake system adapter."""

import pytest

from fake_system import FakeSystem
from process_panel.runs import Project
from process_panel.service import PanelService, StopOutcome


@pytest.fixture
def system() -> FakeSystem:
    return FakeSystem()


def make_service(system: FakeSystem) -> PanelService:
    return PanelService(system, stop_timeout=0)


def test_one_npm_script_with_one_port_is_one_run(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\shop")
    term = system.terminal()
    npm = system.npm("run", "dev", cwd=r"C:\dev\shop", parent=term)
    system.node(r"C:\dev\shop\node_modules\vite\bin\vite.js", parent=npm, ports=(5173,))

    [run] = make_service(system).list_runs()

    assert run.project == Project(name="shop", path=r"C:\dev\shop")
    assert run.script == "dev"
    assert run.ports == (5173,)
    assert run.root_pid == npm


def test_nested_npm_scripts_form_one_run_with_ports_of_all_descendants(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\shop")
    term = system.terminal()
    npm = system.npm("run", "dev", cwd=r"C:\dev\shop", parent=term)
    shell = system.spawn("cmd.exe", parent=npm, cmdline=("cmd.exe", "/d", "/s", "/c", "concurrently ..."))
    concurrently = system.node(r"C:\dev\shop\node_modules\concurrently\dist\bin\concurrently.js", parent=shell)
    web = system.npm("run", "web", cwd=r"C:\dev\shop", parent=concurrently)
    system.node("vite.js", parent=system.spawn("cmd.exe", parent=web), ports=(5173,))
    api = system.npm("run", "api", cwd=r"C:\dev\shop", parent=concurrently)
    system.node("server.js", parent=system.spawn("cmd.exe", parent=api), ports=(3000, 3001))

    [run] = make_service(system).list_runs()

    assert run.root_pid == npm
    assert run.script == "dev"
    assert run.ports == (3000, 3001, 5173)


def test_two_runs_of_one_project_are_two_runs(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\shop")
    first = system.npm("run", "dev", cwd=r"C:\dev\shop", parent=system.terminal())
    system.node("vite.js", parent=first, ports=(5173,))
    second = system.npm("run", "preview", cwd=r"C:\dev\shop", parent=system.terminal())
    system.node("vite.js", "preview", parent=second, ports=(4173,))

    runs = make_service(system).list_runs()

    shop = Project(name="shop", path=r"C:\dev\shop")
    assert {(r.root_pid, r.project, r.script, r.ports) for r in runs} == {
        (first, shop, "dev", (5173,)),
        (second, shop, "preview", (4173,)),
    }


def test_run_started_from_a_subfolder_belongs_to_the_project_with_package_json(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\shop")
    system.npm("run", "dev", cwd=r"C:\dev\shop\src\components", parent=system.terminal())

    [run] = make_service(system).list_runs()

    assert run.project == Project(name="shop", path=r"C:\dev\shop")


def test_run_without_a_port_is_listed_with_no_ports(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\lib")
    npm = system.npm("run", "watch", cwd=r"C:\dev\lib", parent=system.terminal())
    system.node(r"C:\dev\lib\node_modules\typescript\bin\tsc", "--watch", parent=npm)

    [run] = make_service(system).list_runs()

    assert run.script == "watch"
    assert run.ports == ()


@pytest.mark.parametrize(
    ("node", "npm_cli"),
    [
        pytest.param(
            r"C:\Users\dev\AppData\Local\Volta\tools\image\node\24.12.0\node.exe",
            r"C:\Users\dev\AppData\Local\Volta\tools\image\npm\11.6.2\bin\npm-cli.js",
            id="volta",
        ),
        pytest.param(
            r"C:\Users\dev\AppData\Local\fnm_multishells\1234_5678\node.exe",
            r"C:\Users\dev\AppData\Local\fnm_multishells\1234_5678\node_modules\npm\bin\npm-cli.js",
            id="fnm",
        ),
    ],
)
def test_npm_started_through_a_node_manager_shim_is_found(system: FakeSystem, node: str, npm_cli: str) -> None:
    system.add_project(r"C:\dev\shop")
    shim = system.spawn("npm.exe", parent=system.terminal(), cmdline=("npm.exe", "run", "dev"))
    npm = system.npm("run", "dev", cwd=r"C:\dev\shop", parent=shim, node=node, npm_cli=npm_cli)
    system.node("vite.js", parent=npm, ports=(5173,))

    [run] = make_service(system).list_runs()

    shop = Project(name="shop", path=r"C:\dev\shop")
    assert (run.root_pid, run.project, run.script, run.ports) == (npm, shop, "dev", (5173,))


@pytest.mark.parametrize(
    ("args", "script"),
    [
        (("start",), "start"),
        (("test",), "test"),
        (("run-script", "build:watch"), "build:watch"),
        (("run", "dev", "--", "--port", "3000"), "dev"),
        (("--silent", "run", "dev"), "dev"),
        (("--prefix", "web", "run", "dev"), "dev"),
        (("-w", "packages/web", "run-script", "dev"), "dev"),
        (("--prefix", "web", "start"), "start"),
        (("run", "-w", "packages/web", "dev"), "dev"),
        (("run", "--workspace=packages/web", "--if-present", "dev"), "dev"),
        (("t",), "test"),
        (("tst",), "test"),
        (("--registry", "http://registry.local", "start"), "start"),
        (("--registry", "http://registry.local", "run", "dev"), "dev"),
        (("run", "--script-shell", "bash", "dev"), "dev"),
        (("install-test",), "test"),
        (("cit",), "test"),
    ],
)
def test_script_is_read_from_run_run_script_and_shorthands(
    system: FakeSystem, args: tuple[str, ...], script: str
) -> None:
    system.add_project(r"C:\dev\app")
    system.npm(*args, cwd=r"C:\dev\app", parent=system.terminal())

    [run] = make_service(system).list_runs()

    assert run.script == script


def test_run_start_time_is_the_start_time_of_the_root(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\shop")
    npm = system.npm("run", "dev", cwd=r"C:\dev\shop", parent=system.terminal(), started_at=1_700_000_500.0)
    system.spawn("node.exe", parent=npm, cmdline=("node.exe", "vite.js"), started_at=1_700_000_501.0)

    [run] = make_service(system).list_runs()

    assert run.started_at == 1_700_000_500.0


def test_orphan_older_than_its_reused_parent_pid_is_not_part_of_the_run(system: FakeSystem) -> None:
    # The orphan's parent died long ago; Windows then gave its PID to a new npm process.
    system.add_project(r"C:\dev\shop")
    system.spawn("postgres.exe", parent=4242, ports=(5432,), started_at=1_600_000_000.0)
    system.spawn(
        "node.exe",
        pid=4242,
        parent=system.terminal(),
        cmdline=("node.exe", "npm-cli.js", "run", "dev"),
        cwd=r"C:\dev\shop",
    )

    [run] = make_service(system).list_runs()

    assert run.ports == ()


def test_stop_leaves_alone_an_orphan_older_than_its_reused_parent_pid(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\shop")
    postgres = system.spawn("postgres.exe", parent=4242, ports=(5432,), started_at=1_600_000_000.0)
    system.spawn(
        "node.exe",
        pid=4242,
        parent=system.terminal(),
        cmdline=("node.exe", "npm-cli.js", "run", "dev"),
        cwd=r"C:\dev\shop",
    )

    result = make_service(system).stop_by_pid(4242)

    assert result.outcome is StopOutcome.STOPPED
    assert system.is_alive(postgres)


def nested_dev_run(system: FakeSystem) -> tuple[int, int, list[int]]:
    """`npm run dev` in shop that runs two nested npm scripts; returns (terminal, root, tree)."""
    system.add_project(r"C:\dev\shop")
    term = system.terminal()
    npm = system.npm("run", "dev", cwd=r"C:\dev\shop", parent=term)
    concurrently = system.node("concurrently.js", parent=system.spawn("cmd.exe", parent=npm))
    web = system.npm("run", "web", cwd=r"C:\dev\shop", parent=concurrently)
    vite = system.node("vite.js", parent=web, ports=(5173,))
    api = system.npm("run", "api", cwd=r"C:\dev\shop", parent=concurrently)
    server = system.node("server.js", parent=api, ports=(3000,))
    return term, npm, [npm, concurrently, web, vite, api, server]


def test_stop_by_port_ends_the_whole_run_tree_and_frees_its_ports(system: FakeSystem) -> None:
    term, npm, tree = nested_dev_run(system)

    result = make_service(system).stop_by_port(3000)

    assert result.outcome is StopOutcome.STOPPED
    assert result.run is not None and result.run.root_pid == npm
    assert result.run.ports == (3000, 5173)
    assert not any(system.is_alive(pid) for pid in tree)
    assert system.is_alive(term)


def test_stop_on_a_port_without_a_run_reports_no_run_and_stops_nothing(system: FakeSystem) -> None:
    _, _, tree = nested_dev_run(system)
    postgres = system.spawn("postgres.exe", ports=(5432,))

    service = make_service(system)

    assert service.stop_by_port(5432).outcome is StopOutcome.NO_RUN
    assert service.stop_by_port(8080).outcome is StopOutcome.NO_RUN
    assert system.is_alive(postgres)
    assert all(system.is_alive(pid) for pid in tree)


def test_ports_still_held_after_the_stop_are_reported_busy(system: FakeSystem) -> None:
    _, npm, tree = nested_dev_run(system)
    server = tree[-1]
    system.make_never_end(server)

    result = make_service(system).stop_by_port(5173)

    assert result.outcome is StopOutcome.PORTS_BUSY
    assert result.busy_ports == (3000,)
    assert result.run is not None and result.run.root_pid == npm


def test_stop_waits_for_ports_that_take_a_moment_to_free(system: FakeSystem) -> None:
    _, _, tree = nested_dev_run(system)
    system.make_slow_to_exit(tree[-1], snapshots=3)
    service = PanelService(system, stop_timeout=2, poll_interval=0.01)

    result = service.stop_by_port(3000)

    assert result.outcome is StopOutcome.STOPPED


def test_stop_by_root_pid_ends_a_run_without_ports(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\lib")
    term = system.terminal()
    npm = system.npm("run", "watch", cwd=r"C:\dev\lib", parent=term)
    tsc = system.node("tsc", "--watch", parent=npm)

    result = make_service(system).stop_by_pid(npm)

    assert result.outcome is StopOutcome.STOPPED
    assert result.run is not None and result.run.script == "watch"
    assert not system.is_alive(npm) and not system.is_alive(tsc)
    assert system.is_alive(term)


def test_stop_by_a_pid_that_is_not_a_run_root_reports_no_run_and_stops_nothing(system: FakeSystem) -> None:
    term, _, tree = nested_dev_run(system)
    service = make_service(system)

    assert service.stop_by_pid(tree[-1]).outcome is StopOutcome.NO_RUN
    assert service.stop_by_pid(term).outcome is StopOutcome.NO_RUN
    assert service.stop_by_pid(99999).outcome is StopOutcome.NO_RUN
    assert all(system.is_alive(pid) for pid in [term, *tree])


def test_run_that_ended_on_its_own_leaves_the_list(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\shop")
    npm = system.npm("run", "dev", cwd=r"C:\dev\shop", parent=system.terminal())
    service = make_service(system)
    assert len(service.list_runs()) == 1

    system.exit(npm)

    assert service.list_runs() == []


def test_node_processes_not_started_by_npm_are_not_runs(system: FakeSystem) -> None:
    system.node(r"C:\Users\dev\.vscode\extensions\tsserver.js", parent=system.spawn("Code.exe"), ports=(9229,))
    system.spawn("python.exe", parent=system.terminal(), cmdline=("python.exe", "-m", "process_panel"))

    assert make_service(system).list_runs() == []


def test_stop_of_a_run_without_ports_whose_processes_survive_is_not_reported_as_done(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\lib")
    npm = system.npm("run", "watch", cwd=r"C:\dev\lib", parent=system.terminal())
    tsc = system.node("tsc", "--watch", parent=npm)
    system.make_never_end(tsc)

    result = make_service(system).stop_by_pid(npm)

    assert result.outcome is StopOutcome.STILL_RUNNING


def test_process_with_an_unreadable_start_time_still_belongs_to_its_run(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\shop")
    npm = system.npm("run", "dev", cwd=r"C:\dev\shop", parent=system.terminal())
    system.node("vite.js", parent=npm, ports=(5173,), started_at=None)

    [run] = make_service(system).list_runs()

    assert run.ports == (5173,)


def test_run_whose_root_start_time_is_unreadable_has_no_start_time(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\shop")
    npm = system.npm("run", "dev", cwd=r"C:\dev\shop", parent=system.terminal(), started_at=None)
    system.node("vite.js", parent=npm, ports=(5173,))

    [run] = make_service(system).list_runs()

    assert (run.started_at, run.ports) == (None, (5173,))


@pytest.mark.parametrize(
    "args",
    [
        ("install",),
        ("install", "test"),
        ("install", "run", "dev"),
        ("ci",),
        ("exec", "vite"),
        ("exec", "vitest", "run", "src"),
        ("run",),
        (),
    ],
    ids=[
        "install",
        "install-a-package-named-test",
        "install-packages-named-run-and-dev",
        "ci",
        "exec",
        "exec-with-a-run-argument",
        "run-without-script",
        "bare-npm",
    ],
)
def test_npm_commands_that_run_no_script_are_not_runs(system: FakeSystem, args: tuple[str, ...]) -> None:
    system.add_project(r"C:\dev\app")
    system.npm(*args, cwd=r"C:\dev\app", parent=system.terminal(), ports=(9000,))

    assert make_service(system).list_runs() == []


def test_npm_script_started_under_a_non_script_npm_command_is_the_run_root(system: FakeSystem) -> None:
    system.add_project(r"C:\dev\app")
    exec_ = system.npm("exec", "concurrently", cwd=r"C:\dev\app", parent=system.terminal())
    dev = system.npm("run", "dev", cwd=r"C:\dev\app", parent=exec_)
    system.node("vite.js", parent=dev, ports=(5173,))

    [run] = make_service(system).list_runs()

    assert (run.root_pid, run.script, run.ports) == (dev, "dev", (5173,))


# --- Runs the Panel has no access to (started as administrator) ---------------


def test_inaccessible_node_on_a_port_is_a_run_with_empty_unreadable_fields(system: FakeSystem) -> None:
    node = system.spawn("node.exe", parent=system.terminal(), ports=(5173,), accessible=False)

    [run] = make_service(system).list_runs()

    assert (run.root_pid, run.project, run.script, run.ports) == (node, None, "", (5173,))


def admin_dev_run(system: FakeSystem) -> tuple[int, int, list[int]]:
    """`npm run dev` started as administrator, nothing of it readable; returns (terminal, root, tree)."""
    term = system.terminal()
    npm = system.spawn("node.exe", parent=term, accessible=False)
    shell = system.spawn("cmd.exe", parent=npm, accessible=False)
    vite = system.spawn("node.exe", parent=shell, ports=(5173,), accessible=False)
    esbuild = system.spawn("esbuild.exe", parent=vite, accessible=False)
    return term, vite, [vite, esbuild]


def test_stop_of_an_inaccessible_run_ends_its_tree_with_administrator_rights(system: FakeSystem) -> None:
    term, vite, tree = admin_dev_run(system)

    result = make_service(system).stop_by_port(5173)

    assert result.outcome is StopOutcome.STOPPED
    assert result.run is not None and result.run.root_pid == vite
    assert not any(system.is_alive(pid) for pid in tree)
    assert system.is_alive(term)
    assert system.elevation_prompts == 1


def test_refused_administrator_rights_are_reported_and_leave_the_run_running(system: FakeSystem) -> None:
    _, vite, tree = admin_dev_run(system)
    system.refuse_elevation()
    service = make_service(system)

    result = service.stop_by_port(5173)

    assert result.outcome is StopOutcome.ELEVATION_REFUSED
    assert result.run is not None and result.run.root_pid == vite
    assert all(system.is_alive(pid) for pid in tree)
    assert [run.root_pid for run in service.list_runs()] == [vite]


def test_administrator_rights_windows_cannot_ask_for_are_reported_and_leave_the_run_running(
    system: FakeSystem,
) -> None:
    _, vite, tree = admin_dev_run(system)
    system.fail_elevation("Запрос прав администратора отключён политикой.")

    result = make_service(system).stop_by_port(5173)

    assert result.outcome is StopOutcome.ELEVATION_FAILED
    assert result.error == "Запрос прав администратора отключён политикой."
    assert result.run is not None and result.run.root_pid == vite
    assert all(system.is_alive(pid) for pid in tree)


def test_admin_npm_script_with_a_readable_command_line_is_a_run_without_project(system: FakeSystem) -> None:
    # Windows may let a non-administrator read an elevated process's command line but not its working folder.
    system.add_project(r"C:\dev\shop")
    npm = system.spawn(
        "node.exe",
        parent=system.terminal(),
        cmdline=("node.exe", "npm-cli.js", "run", "dev"),
        accessible=False,
    )
    vite = system.spawn("node.exe", parent=npm, cmdline=("node.exe", "vite.js"), ports=(5173,), accessible=False)
    service = make_service(system)

    [run] = service.list_runs()
    result = service.stop_by_port(5173)

    assert (run.root_pid, run.project, run.script, run.ports) == (npm, None, "dev", (5173,))
    assert result.outcome is StopOutcome.STOPPED
    assert not system.is_alive(npm) and not system.is_alive(vite)
    assert system.elevation_prompts == 1


def test_inaccessible_node_with_a_readable_non_npm_command_line_is_not_a_run(system: FakeSystem) -> None:
    system.spawn("node.exe", parent=system.terminal(), cmdline=("node.exe", "server.js"), ports=(3000,), accessible=False)

    assert make_service(system).list_runs() == []


def test_stop_of_an_ordinary_run_asks_for_no_administrator_rights(system: FakeSystem) -> None:
    nested_dev_run(system)

    assert make_service(system).stop_by_port(5173).outcome is StopOutcome.STOPPED
    assert system.elevation_prompts == 0
