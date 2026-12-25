from dataclasses import dataclass
from typing import Iterable

DEFAULT_ALLOWLIST = (
    "org.gradle.launcher.daemon.bootstrap.GradleDaemon",
    "org.jetbrains.kotlin.daemon.KotlinCompileDaemon",
)
DEFAULT_DENYLIST = (
    "com.intellij.",
    "org.jetbrains.idea",
    "/Android Studio",
)
JAVA_NAMES = frozenset({"java", "javaw"})


@dataclass(frozen=True)
class ProcessSnapshot:
    pid: int
    name: str
    cmdline: tuple[str, ...]
    rss: int
    cpu_percent: float
    create_time: float | None = None


@dataclass(frozen=True)
class PolicyConfig:
    idle_seconds: float = 60.0
    busy_cpu_percent: float = 10.0
    min_available_percent: float = 15.0
    min_rss: int = 0
    max_kills: int = 1
    allowlist: tuple[str, ...] = DEFAULT_ALLOWLIST
    denylist: tuple[str, ...] = DEFAULT_DENYLIST


@dataclass(frozen=True)
class _IdleState:
    create_time: float | None
    idle_since: float | None


class IdleTracker:
    """Tracks how long each process has stayed below the busy CPU threshold."""

    def __init__(self) -> None:
        self._states: dict[int, _IdleState] = {}

    def update(
        self,
        snapshots: Iterable[ProcessSnapshot],
        now: float,
        busy_cpu_percent: float,
    ) -> None:
        seen: dict[int, _IdleState] = {}
        for snapshot in snapshots:
            previous = self._states.get(snapshot.pid)
            if previous is not None and previous.create_time != snapshot.create_time:
                previous = None

            if snapshot.cpu_percent > busy_cpu_percent:
                idle_since = None
            elif previous is not None and previous.idle_since is not None:
                idle_since = previous.idle_since
            else:
                idle_since = now

            seen[snapshot.pid] = _IdleState(snapshot.create_time, idle_since)

        self._states = seen

    def idle_seconds(self, pid: int, create_time: float | None, now: float) -> float:
        state = self._states.get(pid)

        if state is None or state.create_time != create_time:
            return 0.0

        if state.idle_since is None:
            return 0.0

        return max(0.0, now - state.idle_since)


def is_protected(snapshot: ProcessSnapshot, config: PolicyConfig) -> bool:
    command = " ".join(snapshot.cmdline).lower()

    return any(pattern.lower() in command for pattern in config.denylist)


def is_disposable_jvm(snapshot: ProcessSnapshot, config: PolicyConfig) -> bool:
    if snapshot.name.lower() not in JAVA_NAMES:
        return False

    command = " ".join(snapshot.cmdline).lower()

    return any(pattern.lower() in command for pattern in config.allowlist)


def choose_victims(
    snapshots: Iterable[ProcessSnapshot],
    tracker: IdleTracker,
    config: PolicyConfig,
    now: float,
    available_percent: float,
) -> list[ProcessSnapshot]:
    if available_percent >= config.min_available_percent:
        return []

    if config.max_kills <= 0:
        return []

    candidates: list[tuple[int, int, ProcessSnapshot]] = []

    for snapshot in snapshots:
        if is_protected(snapshot, config):
            continue

        if not is_disposable_jvm(snapshot, config):
            continue

        if snapshot.rss < config.min_rss:
            continue

        idle = tracker.idle_seconds(snapshot.pid, snapshot.create_time, now)
        if idle < config.idle_seconds:
            continue

        candidates.append((snapshot.rss, snapshot.pid, snapshot))

    candidates.sort(key=lambda item: (-item[0], item[1]))

    return [snapshot for _, _, snapshot in candidates[: config.max_kills]]
