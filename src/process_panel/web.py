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
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from process_panel.runs import RunId
from process_panel.service import PanelService, RunStatus, RunWithStatus, StopOutcome, StopResult
from process_panel.texts import RUN_STATUS_TEXT, describe, format_uptime, stop_message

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
    status_text: str
    label: str
    """The Run in one line, to name it in a Stop's result."""


class StopRequest(BaseModel):
    """Exactly one of `port` and `pid` (the Run's root PID).

    With `pid`, the page also sends `started_at` (the root's start time, possibly
    null): the Stop then refuses a new process that reused the PID.
    """

    port: int | None = Field(default=None, ge=1, le=65535)
    pid: int | None = Field(default=None, ge=1)
    started_at: float | None = None


INVALID_STOP_REQUEST = (
    "Неверный запрос остановки: нужен либо port (от 1 до 65535), "
    "либо pid (целое число больше 0) и started_at (число или null)."
)
"""/api/stop is the only operation with a request body, so every validation error is about it."""


StopCode = Literal["stopped", "ports_busy", "still_running", "no_run", "elevation_refused", "elevation_failed"]

STOP_CODES: dict[StopOutcome, StopCode] = {
    StopOutcome.STOPPED: "stopped",
    StopOutcome.PORTS_BUSY: "ports_busy",
    StopOutcome.STILL_RUNNING: "still_running",
    StopOutcome.NO_RUN: "no_run",
    StopOutcome.ELEVATION_REFUSED: "elevation_refused",
    StopOutcome.ELEVATION_FAILED: "elevation_failed",
}
"""The API's name for each Stop outcome; the page treats only `stopped` as success."""


class StopView(BaseModel):
    outcome: StopCode
    message: str
    busy_ports: list[int]


def create_app(service: PanelService) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    # A web site the user visits must not reach the Panel through a domain that resolves to 127.0.0.1.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"])
    page = files("process_panel").joinpath("page.html").read_text(encoding="utf-8")

    @app.exception_handler(RequestValidationError)
    def invalid_stop_request(request: Request, error: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": INVALID_STOP_REQUEST}, status_code=422)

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
            no_run = f"Нет запуска с PID {request.pid}: он уже завершился."
            if "started_at" in request.model_fields_set:
                return _stop_view(service.stop_run(RunId(request.pid, request.started_at)), no_run)
            return _stop_view(service.stop_by_pid(request.pid), no_run)
        if request.port is not None and request.pid is None:
            return _stop_view(service.stop_by_port(request.port), f"На порту {request.port} нет запуска.")
        return JSONResponse({"detail": INVALID_STOP_REQUEST}, status_code=422)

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
        status_text=RUN_STATUS_TEXT[listed.status],
        label=describe(run),
    )


def _stop_view(result: StopResult, no_run_message: str) -> StopView:
    return StopView(
        outcome=STOP_CODES[result.outcome],
        message=stop_message(result, no_run_message),
        busy_ports=list(result.busy_ports),
    )
