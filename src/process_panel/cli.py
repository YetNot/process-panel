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
  panel stop --pid <pid>   остановить запуск по PID корня (столбец PID в таблице)"""

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    args = sys.argv[1:] if argv is None else argv
    match args:
        case []:
            return show_runs(PanelService(PsutilSystem()))
        case ["-h" | "--help" | "help"]:
            print(USAGE)
            return EXIT_OK
        case ["stop", "--pid", pid]:
            number = _parse_number(pid, "PID")
            if number is None:
                return EXIT_USAGE
            return report_stop(PanelService(PsutilSystem()).stop_by_pid(number), f"Нет запуска с PID {number}.")
        case ["stop", port]:
            number = _parse_number(port, "Порт", upper=65535)
            if number is None:
                return EXIT_USAGE
            return report_stop(PanelService(PsutilSystem()).stop_by_port(number), f"На порту {number} нет запуска.")
        case _:
            print(f"Непонятная команда: panel {' '.join(args)}\n\n{USAGE}", file=sys.stderr)
            return EXIT_USAGE


def show_runs(service: PanelService) -> int:
    runs = sorted(service.list_runs(), key=lambda r: r.started_at)
    if not runs:
        print("Запусков нет: ни один npm-скрипт сейчас не работает.")
        return EXIT_OK
    now = time.time()
    header = ("Проект", "Скрипт", "Порты", "Время жизни", "PID", "Путь")
    rows = [
        (
            run.project_name or "—",
            run.script or "—",
            _ports(run.ports),
            _uptime(now - run.started_at),
            str(run.root_pid),
            run.project_path or "—",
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
            freed = f" Порты свободны: {_ports(run.ports)}." if run.ports else ""
            print(f"Запуск остановлен: {_describe(run)}.{freed}")
            return EXIT_OK
        case StopOutcome.PORTS_BUSY, Run() as run:
            print(
                f"Запуск {_describe(run)} остановлен, но порты всё ещё заняты: {_ports(result.busy_ports)}.",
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
    details = ", ".join(part for part in (run.script, f"PID {run.root_pid}") if part)
    return f"{run.project_name} ({details})" if run.project_name else details


def _ports(ports: tuple[int, ...]) -> str:
    return ", ".join(map(str, ports)) if ports else "без порта"


def _uptime(seconds: float) -> str:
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
