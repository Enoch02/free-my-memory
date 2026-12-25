import os
import time

import psutil

from .policy import ProcessSnapshot


def protected_pids() -> set[int]:
    """Return this process and all of its ancestors."""
    pids: set[int] = set()

    try:
        process = psutil.Process(os.getpid())
    except psutil.Error:
        return {os.getpid()}

    while process is not None:
        pids.add(process.pid)

        try:
            process = process.parent()
        except psutil.Error:
            break

    return pids


class ProcessSampler:
    """Turns psutil process data into snapshots with per-process CPU usage."""

    _ATTRS = [
        "pid",
        "name",
        "cmdline",
        "memory_info",
        "create_time",
        "cpu_times",
        "status",
    ]

    def __init__(self, excluded_pids: set[int] | None = None) -> None:
        self.excluded_pids = set(excluded_pids or ())
        self._last_cpu: dict[int, tuple[float | None, float]] = {}
        self._last_sample: float | None = None

    def snapshot(self, now: float | None = None) -> list[ProcessSnapshot]:
        sampled_at = time.monotonic() if now is None else now
        elapsed = (
            sampled_at - self._last_sample if self._last_sample is not None else 0.0
        )

        snapshots: list[ProcessSnapshot] = []
        next_cpu: dict[int, tuple[float | None, float]] = {}

        for process in psutil.process_iter(attrs=self._ATTRS, ad_value=None):
            info = process.info
            pid = info.get("pid")

            if pid is None or pid in self.excluded_pids:
                continue
            if info.get("status") == psutil.STATUS_ZOMBIE:
                continue

            cpu_times = info.get("cpu_times")
            create_time = info.get("create_time")
            cpu_percent = 0.0

            if cpu_times is not None:
                total_cpu = cpu_times.user + cpu_times.system
                previous = self._last_cpu.get(pid)

                if previous is not None and previous[0] == create_time and elapsed > 0:
                    cpu_percent = max(0.0, (total_cpu - previous[1]) / elapsed * 100.0)

                next_cpu[pid] = (create_time, total_cpu)

            memory_info = info.get("memory_info")
            snapshots.append(
                ProcessSnapshot(
                    pid=pid,
                    name=info.get("name") or "",
                    cmdline=tuple(info.get("cmdline") or ()),
                    rss=memory_info.rss if memory_info is not None else 0,
                    cpu_percent=cpu_percent,
                    create_time=create_time,
                )
            )

        self._last_cpu = next_cpu
        self._last_sample = sampled_at

        return snapshots


def available_memory_percent() -> float:
    memory = psutil.virtual_memory()

    if memory.total <= 0:
        return 100.0

    return memory.available / memory.total * 100.0


def terminate_process_tree(pid: int, timeout: float = 5.0) -> bool:
    """Send SIGTERM, wait, then SIGKILL any surviving process and children."""
    try:
        process = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return False
    except psutil.Error:
        return False

    try:
        children: list[psutil.Process] = process.children(recursive=True)
    except psutil.Error:
        children = []

    targets: list[psutil.Process] = [process, *children]

    for target in targets:
        try:
            target.terminate()
        except psutil.Error:
            pass

    _, alive = psutil.wait_procs(targets, timeout=timeout)

    for target in alive:
        try:
            target.kill()
        except psutil.Error:
            pass

    if alive:
        try:
            psutil.wait_procs(alive, timeout=1.0)
        except psutil.Error:
            pass

    return True
