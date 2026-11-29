"""Terminal commands: a thin wrapper over the Panel service. All output is in Russian."""

import sys
import time

from process_panel.psutil_system import PsutilSystem
from process_panel.runs import Run
from process_panel.service import PanelService, StopOutcome, StopResult

USAGE = """\
Использование:
  panel                    показать текущие запуски npm-скриптов
  panel stop <порт>        остановить запуск, который держит этот порт
  panel stop --pid <pid>   остановить запуск по PID корня (столбец PID в таблице)
  panel web                открыть панель в браузере: http://127.0.0.1:4747 (Ctrl+C закрывает)"""

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    args = sys.argv[1:] if argv is None else argv
    service = PanelService(PsutilSystem())
    match args:
        case []:
            return show_runs(service)
        case ["-h" | "--help" | "help"]:
            print(USAGE)
            return EXIT_OK
        case ["web"]:
            from process_panel.web import serve  # FastAPI loads only for the page, so `panel` stays fast

            return serve(service)
        case ["stop", "--pid", text]:
            if (pid := _parse_number(text, "PID")) is None:
                return EXIT_USAGE
            return report_stop(service.stop_by_pid(pid), f"Нет запуска с PID {pid}.")
        case ["stop", text]:
            if (port := _parse_number(text, "Порт", upper=65535)) is None:
                return EXIT_USAGE
            return report_stop(service.stop_by_port(port), f"На порту {port} нет запуска.")
        case _:
            print(f"Непонятная команда: panel {' '.join(args)}\n\n{USAGE}", file=sys.stderr)
            return EXIT_USAGE


def show_runs(service: PanelService) -> int:
    runs = sorted(service.list_runs(), key=lambda r: r.started_at or 0.0)
    if not runs:
        print("Запусков нет: ни один npm-скрипт сейчас не работает.")
        return EXIT_OK
    now = time.time()
    header = ("Проект", "Скрипт", "Порты", "Время жизни", "PID", "Путь")
    rows = [
        (
            run.project.name if run.project else "—",
            run.script or "—",
            _format_ports(run.ports),
            format_uptime(now - run.started_at) if run.started_at is not None else "—",
            str(run.root_pid),
            run.project.path if run.project else "—",
        )
        for run in runs
    ]
    widths = [max(len(row[i]) for row in [header, *rows]) for i in range(len(header))]
    for row in [header, *rows]:
        print("  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip())
    return EXIT_OK


def report_stop(result: StopResult, no_run_message: str) -> int:
    match result.outcome, result.run:
        case StopOutcome.PORTS_FREE, Run() as run:
            freed = f" Порты свободны: {_format_ports(run.ports)}." if run.ports else ""
            print(f"Запуск остановлен: {_describe(run)}.{freed}")
            return EXIT_OK
        case StopOutcome.PORTS_BUSY, Run() as run:
            print(
                f"Запуск {_describe(run)} остановлен, но порты всё ещё заняты: {_format_ports(result.busy_ports)}.",
                file=sys.stderr,
            )
            return EXIT_FAILED
        case StopOutcome.STILL_RUNNING, Run() as run:
            print(f"Запуск {_describe(run)} не остановлен: его процессы не завершились.", file=sys.stderr)
            return EXIT_FAILED
        case StopOutcome.ELEVATION_REFUSED, Run() as run:
            print(
                f"Запуск {_describe(run)} не остановлен: он запущен от администратора, "
                "а права администратора не выданы (запрос Windows отклонён).",
                file=sys.stderr,
            )
            return EXIT_FAILED
        case _:
            print(no_run_message, file=sys.stderr)
            return EXIT_FAILED


def _parse_number(text: str, what: str, upper: int | None = None) -> int | None:
    if text.isdigit() and int(text) > 0 and (upper is None or int(text) <= upper):
        return int(text)
    limit = f" от 1 до {upper}" if upper else ""
    print(f"{what} должен быть целым числом{limit}, а не «{text}».\n\n{USAGE}", file=sys.stderr)
    return None


def _describe(run: Run) -> str:
    details = f"{run.script}, PID {run.root_pid}" if run.script else f"PID {run.root_pid}"
    return f"{run.project.name} ({details})" if run.project else details


def _format_ports(ports: tuple[int, ...]) -> str:
    return ", ".join(map(str, ports)) if ports else "без порта"


def format_uptime(seconds: float) -> str:
    minutes, secs = divmod(max(int(seconds), 0), 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    if days:
        return f"{days} д {hours} ч"
    if hours:
        return f"{hours} ч {minutes} мин"
    if minutes:
        return f"{minutes} мин"
    return f"{secs} с"
