"""Russian text that both the terminal and the web page show for Runs and Stops."""

from process_panel.runs import Run
from process_panel.service import RunStatus, StopOutcome, StopResult

DASH = "—"
"""Shown in place of a field that is empty or could not be read."""

RUN_STATUS_TEXT = {
    RunStatus.RUNNING: "Работает",
    RunStatus.STOPPED: "Остановлен",
}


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


def format_ports(ports: tuple[int, ...]) -> str:
    return ", ".join(map(str, ports)) if ports else "без порта"


def project_label(run: Run) -> str:
    """The Project's folder name, or a dash when the Run has no known Project."""
    return run.project.name if run.project else DASH


def describe(run: Run) -> str:
    """The Run in one line, e.g. `shop (dev, PID 1234)`."""
    details = f"{run.script}, PID {run.root_pid}" if run.script else f"PID {run.root_pid}"
    return f"{run.project.name} ({details})" if run.project else details


def stop_message(result: StopResult, no_run: str) -> str:
    """What came of a Stop, without naming the Run; `no_run` is shown when there was no Run to stop."""
    run = result.run
    if run is None:
        return no_run
    match result.outcome:
        case StopOutcome.STOPPED:
            return f"Запуск остановлен. Порты свободны: {format_ports(run.ports)}." if run.ports else "Запуск остановлен."
        case StopOutcome.PORTS_BUSY:
            return f"Остановка не удалась: порты всё ещё заняты: {format_ports(result.busy_ports)}."
        case StopOutcome.STILL_RUNNING:
            freed = "порты свободны, но " if run.ports else ""
            return f"Остановка не удалась: {freed}процессы запуска не завершились."
        case StopOutcome.ELEVATION_REFUSED:
            return (
                "Остановка не выполнена: запуск работает от администратора, "
                "а права администратора не выданы (запрос Windows отклонён)."
            )
        case StopOutcome.ELEVATION_FAILED:
            return (
                "Остановка не выполнена: запуск работает от администратора, "
                f"а Windows не смогла запросить права администратора. Ответ Windows: {result.error}"
            )
        case StopOutcome.NO_RUN:
            return no_run
