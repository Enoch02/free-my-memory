from fmm_cli.policy import (
    IdleTracker,
    PolicyConfig,
    ProcessSnapshot,
    choose_victims,
    is_protected,
)

GRADLE = (
    "/opt/android-studio/jbr/bin/java",
    "-Xmx1g",
    "org.gradle.launcher.daemon.bootstrap.GradleDaemon",
    "8.7",
)
KOTLIN = (
    "/opt/android-studio/jbr/bin/java",
    "-Xmx1g",
    "org.jetbrains.kotlin.daemon.KotlinCompileDaemon",
)
ANDROID_STUDIO = (
    "/opt/android-studio/jbr/bin/java",
    "com.intellij.idea.Main",
)


def snapshot(
    pid: int,
    cmdline: tuple[str, ...] = GRADLE,
    *,
    name: str = "java",
    rss: int = 200_000_000,
    cpu_percent: float = 0.0,
    create_time: float = 100.0,
) -> ProcessSnapshot:
    return ProcessSnapshot(
        pid=pid,
        name=name,
        cmdline=cmdline,
        rss=rss,
        cpu_percent=cpu_percent,
        create_time=create_time,
    )


def prime_idle(
    tracker: IdleTracker,
    processes: list[ProcessSnapshot],
    now: float = 0.0,
    busy_cpu_percent: float = 10.0,
) -> None:
    tracker.update(processes, now=now, busy_cpu_percent=busy_cpu_percent)


def test_disposable_jvms_only_killed_after_idle_window():
    gradle = snapshot(1)
    config = PolicyConfig(idle_seconds=60)
    tracker = IdleTracker()
    prime_idle(tracker, [gradle])

    assert choose_victims(
        [gradle], tracker, config, now=59.0, available_percent=5.0
    ) == []
    assert choose_victims(
        [gradle], tracker, config, now=60.0, available_percent=5.0
    ) == [gradle]


def test_idle_timer_resets_when_cpu_goes_busy():
    gradle = snapshot(1)
    config = PolicyConfig(idle_seconds=60)
    tracker = IdleTracker()

    prime_idle(tracker, [gradle], now=0.0)
    busy = snapshot(1, cpu_percent=50.0)
    prime_idle(tracker, [busy], now=30.0)
    prime_idle(tracker, [gradle], now=60.0)

    assert choose_victims(
        [gradle], tracker, config, now=119.0, available_percent=5.0
    ) == []
    assert choose_victims(
        [gradle], tracker, config, now=120.0, available_percent=5.0
    ) == [gradle]


def test_no_victims_when_memory_is_available():
    gradle = snapshot(1)
    config = PolicyConfig(idle_seconds=0, min_available_percent=15)
    tracker = IdleTracker()
    prime_idle(tracker, [gradle])

    assert choose_victims(
        [gradle], tracker, config, now=10.0, available_percent=15.0
    ) == []
    assert choose_victims(
        [gradle], tracker, config, now=10.0, available_percent=14.9
    ) == [gradle]


def test_unknown_and_protected_processes_are_spared():
    gradle = snapshot(1, cmdline=GRADLE)
    kotlin = snapshot(2, cmdline=KOTLIN)
    studio = snapshot(3, cmdline=ANDROID_STUDIO)
    editor = snapshot(4, cmdline=("/usr/bin/code",))
    unrelated_java = snapshot(5, cmdline=("/usr/bin/java", "-jar", "app.jar"))
    config = PolicyConfig(idle_seconds=0, max_kills=10)
    tracker = IdleTracker()
    prime_idle(tracker, [gradle, kotlin, studio, editor, unrelated_java])

    victims = choose_victims(
        [gradle, kotlin, studio, editor, unrelated_java],
        tracker,
        config,
        now=10.0,
        available_percent=5.0,
    )

    assert {victim.pid for victim in victims} == {1, 2}


def test_protected_matches_ide_even_if_allowlisted():
    config = PolicyConfig(allowlist=("Main",), denylist=("com.intellij.",))
    studio = snapshot(1, cmdline=ANDROID_STUDIO)

    assert is_protected(studio, config) is True


def test_picks_largest_idle_victims_and_respects_limits():
    small = snapshot(1, rss=100, create_time=1.0)
    large = snapshot(2, rss=500, create_time=1.0)
    medium = snapshot(3, rss=300, create_time=1.0)
    tiny = snapshot(4, rss=10, create_time=1.0)
    config = PolicyConfig(idle_seconds=0, max_kills=2, min_rss=50)
    tracker = IdleTracker()
    prime_idle(tracker, [small, large, medium, tiny])
    # Update again without the tiny process so its state is dropped.
    tracker.update([small, large, medium], now=1.0, busy_cpu_percent=10.0)

    victims = choose_victims(
        [small, large, medium, tiny],
        tracker,
        config,
        now=10.0,
        available_percent=5.0,
    )

    assert [victim.pid for victim in victims] == [2, 3]
    assert all(victim.pid != 4 for victim in victims)


def test_reused_pid_with_new_create_time_restarts_idle_window():
    old = snapshot(1, create_time=100.0)
    reused = snapshot(1, create_time=200.0)
    config = PolicyConfig(idle_seconds=60)
    tracker = IdleTracker()

    prime_idle(tracker, [old], now=0.0)
    prime_idle(tracker, [reused], now=50.0)

    assert choose_victims(
        [reused], tracker, config, now=100.0, available_percent=5.0
    ) == []
    assert choose_victims(
        [reused], tracker, config, now=110.0, available_percent=5.0
    ) == [reused]


def test_process_that_disappears_must_accrue_idle_time_again():
    gradle = snapshot(1)
    config = PolicyConfig(idle_seconds=60)
    tracker = IdleTracker()

    prime_idle(tracker, [gradle], now=0.0)
    tracker.update([], now=30.0, busy_cpu_percent=10.0)
    prime_idle(tracker, [gradle], now=60.0)

    assert choose_victims(
        [gradle], tracker, config, now=90.0, available_percent=5.0
    ) == []
    assert choose_victims(
        [gradle], tracker, config, now=120.0, available_percent=5.0
    ) == [gradle]
