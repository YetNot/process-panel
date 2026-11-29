"""The web page: a thin wrapper over the Panel service. All page text is in Russian.

`panel web` serves the page and a JSON API of two operations (list Runs, Stop a
Run) on 127.0.0.1:4747 only. One service instance lives as long as the server,
so Runs stopped from the page keep their "stopped" status across page refreshes.
"""

import socket
import sys
import time
import webbrowser
from importlib.resources import files
from typing import Literal

import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from process_panel.cli import format_uptime
from process_panel.service import PanelService, RunStatus, RunWithStatus, StopOutcome, StopResult

HOST = "127.0.0.1"
PORT = 4747
URL = f"http://{HOST}:{PORT}"

EXIT_OK = 0
EXIT_PORT_TAKEN = 1


class RunView(BaseModel):
    root_pid: int
    started_at: float | None
    project_name: str | None
    project_path: str | None
    script: str
    ports: list[int]
    uptime: str | None
    """Formatted uptime of a running Run; None for a stopped one or an unreadable start time."""
    status: Literal["running", "stopped"]


class StopRequest(BaseModel):
    """Exactly one of `port` and `pid` (the Run's root PID)."""

    port: int | None = Field(default=None, ge=1, le=65535)
    pid: int | None = Field(default=None, ge=1)


class StopView(BaseModel):
    outcome: Literal["ports_free", "ports_busy", "still_running", "no_run", "elevation_refused"]
    message: str
    busy_ports: list[int]


def create_app(service: PanelService) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    # A web site the user visits must not reach the Panel through a domain that resolves to 127.0.0.1.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"])
    page = files("process_panel").joinpath("page.html").read_text(encoding="utf-8")

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return page

    @app.get("/api/runs")
    def runs() -> list[RunView]:
        now = time.time()
        listed = sorted(service.list_runs_with_status(), key=lambda r: r.run.started_at or 0.0)
        return [_run_view(r, now) for r in listed]

    @app.post("/api/stop", response_model=StopView)
    def stop(request: StopRequest) -> StopView | JSONResponse:
        if request.pid is not None and request.port is None:
            return _stop_view(service.stop_by_pid(request.pid), f"Нет запуска с PID {request.pid}: он уже завершился.")
        if request.port is not None and request.pid is None:
            return _stop_view(service.stop_by_port(request.port), f"На порту {request.port} нет запуска.")
        return JSONResponse({"detail": "Укажите либо port, либо pid."}, status_code=422)

    return app


def serve(service: PanelService, *, open_browser: bool = True) -> int:
    """Serve the page until Ctrl+C. Exits at once if port 4747 is taken."""
    try:
        sock = _bind()
    except OSError:
        print(
            f"Порт {PORT} занят: возможно, panel web уже запущен в другом терминале.\n"
            f"Откройте {URL} или освободите порт.",
            file=sys.stderr,
        )
        return EXIT_PORT_TAKEN
    config = uvicorn.Config(create_app(service), log_level="warning", access_log=False, timeout_graceful_shutdown=2)
    print(f"Панель открыта: {URL}\nCtrl+C закрывает её.", flush=True)
    if open_browser:
        webbrowser.open(URL)  # the socket already listens, so the browser's request waits for the server
    try:
        uvicorn.Server(config).run(sockets=[sock])
    except KeyboardInterrupt:
        pass  # uvicorn shuts down gracefully, then re-raises Ctrl+C
    finally:
        sock.close()
    print("Панель закрыта.")
    return EXIT_OK


def _bind() -> socket.socket:
    """Listen on 127.0.0.1:4747, or raise OSError if anything already holds the port."""
    with socket.socket() as probe:
        probe.settimeout(0.5)
        if probe.connect_ex((HOST, PORT)) == 0:
            raise OSError(f"port {PORT} is taken")
    sock = socket.socket()
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows: no other socket may share the port
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind((HOST, PORT))
        sock.listen()
    except OSError:
        sock.close()
        raise
    return sock


def _run_view(listed: RunWithStatus, now: float) -> RunView:
    run = listed.run
    running = listed.status is RunStatus.RUNNING
    return RunView(
        root_pid=run.root_pid,
        started_at=run.started_at,
        project_name=run.project.name if run.project else None,
        project_path=run.project.path if run.project else None,
        script=run.script,
        ports=list(run.ports),
        uptime=format_uptime(now - run.started_at) if running and run.started_at is not None else None,
        status="running" if running else "stopped",
    )


def _stop_view(result: StopResult, no_run_message: str) -> StopView:
    match result.outcome:
        case StopOutcome.PORTS_FREE:
            ports = result.run.ports if result.run else ()
            freed = f" Порты свободны: {_join(ports)}." if ports else ""
            return StopView(outcome="ports_free", message=f"Запуск остановлен.{freed}", busy_ports=[])
        case StopOutcome.PORTS_BUSY:
            message = f"Остановка не удалась: порты всё ещё заняты: {_join(result.busy_ports)}."
            return StopView(outcome="ports_busy", message=message, busy_ports=list(result.busy_ports))
        case StopOutcome.STILL_RUNNING:
            message = "Остановка не удалась: порты свободны, но процессы запуска не завершились."
            return StopView(outcome="still_running", message=message, busy_ports=[])
        case StopOutcome.NO_RUN:
            return StopView(outcome="no_run", message=no_run_message, busy_ports=[])
        case StopOutcome.ELEVATION_REFUSED:
            message = (
                "Остановка не выполнена: запуск работает от администратора, "
                "а права администратора не выданы (запрос Windows отклонён)."
            )
            return StopView(outcome="elevation_refused", message=message, busy_ports=[])


def _join(ports: tuple[int, ...]) -> str:
    return ", ".join(map(str, ports))
