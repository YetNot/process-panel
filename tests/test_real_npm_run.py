"""One integration test of the psutil adapter on a real `npm run dev`."""

import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

import psutil
import pytest

from process_panel.psutil_system import PsutilSystem
from process_panel.runs import Run
from process_panel.service import PanelService, StopOutcome

NPM = shutil.which("npm")

pytestmark = pytest.mark.skipif(NPM is None, reason="needs Node and npm")

SERVER = """
const port = Number(process.argv[2]);
require("http").createServer((req, res) => res.end("ok")).listen(port, "127.0.0.1");
"""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
        return port


def port_answers(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def wait_for_run(service: PanelService, port: int, timeout: float = 30) -> Run:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for run in service.list_runs():
            if port in run.ports:
                return run
        time.sleep(0.2)
    pytest.fail(f"no Run on port {port} after {timeout} s")


def test_real_npm_run_dev_is_found_and_stopped(tmp_path: Path) -> None:
    assert NPM is not None
    port = free_port()
    # A nested npm script, as `concurrently` setups have: dev -> serve -> node.
    scripts = {"dev": "npm run serve", "serve": f"node server.js {port}"}
    (tmp_path / "package.json").write_text(json.dumps({"name": "demo", "private": True, "scripts": scripts}))
    (tmp_path / "server.js").write_text(SERVER)
    (tmp_path / "src").mkdir()
    shell = subprocess.Popen(
        [NPM, "run", "dev"], cwd=tmp_path / "src", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    tree: list[psutil.Process] = []
    try:
        service = PanelService(PsutilSystem())
        run = wait_for_run(service, port)
        root = psutil.Process(run.root_pid)
        tree = [root, *root.children(recursive=True)]

        assert run.script == "dev"
        assert run.project_path is not None and os.path.samefile(run.project_path, tmp_path)
        assert port_answers(port)

        result = service.stop_by_port(port)

        assert result.outcome is StopOutcome.PORTS_FREE
        assert not port_answers(port)
        assert [p for p in tree if p.is_running()] == []
    finally:
        for proc in tree:
            if proc.is_running():
                proc.kill()
        shell.kill()
        shell.wait(timeout=10)
