import argparse

import pytest

from fmm_cli import main
from fmm_cli.policy import IdleTracker, PolicyConfig, ProcessSnapshot

GRADLE = (
    "/opt/android-studio/jbr/bin/java",
    "-Xmx1g",
    "org.gradle.launcher.daemon.bootstrap.GradleDaemon",
    "8.7",
)


class FakeSampler:
    def __init__(self, snapshots):
        self.snapshots = snapshots

    def snapshot(self, now=None):
        return list(self.snapshots)


def gradle_snapshot(pid=1, rss=200_000_000, cpu_percent=0.0):
    return ProcessSnapshot(
        pid=pid,
        name="java",
        cmdline=GRADLE,
        rss=rss,
        cpu_percent=cpu_percent,
        create_time=10.0,
    )


def args(**overrides):
    defaults = {
        "delay": 5.0,
        "idle_seconds": 60.0,
        "mem_threshold": 15.0,
        "max_kills": 1,
        "once": False,
        "max_runtime": None,
        "dry_run": False,
        "verbose": False,
    }
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


def test_scan_once_needs_idle_window_and_low_memory():
    process = gradle_snapshot()
    sampler = FakeSampler([process])
    tracker = IdleTracker()
    config = PolicyConfig(idle_seconds=60, min_available_percent=15)
    killed = []

    first = main.scan_once(
        sampler,
        tracker,
        config,
        now=0.0,
        available_percent=5.0,
        killer=killed.append,
    )
    second = main.scan_once(
        sampler,
        tracker,
        config,
        now=60.0,
        available_percent=20.0,
        killer=killed.append,
    )
    third = main.scan_once(
        sampler,
        tracker,
        config,
        now=60.0,
        available_percent=5.0,
        killer=killed.append,
    )

    assert first == []
    assert second == []
    assert [victim.pid for victim in third] == [1]
    assert killed == [1]


def test_scan_once_dry_run_does_not_kill():
    process = gradle_snapshot()
    sampler = FakeSampler([process])
    tracker = IdleTracker()
    config = PolicyConfig(idle_seconds=0, max_kills=1)
    killed = []
    tracker.update([process], now=0.0, busy_cpu_percent=10.0)

    victims = main.scan_once(
        sampler,
        tracker,
        config,
        now=0.0,
        available_percent=5.0,
        dry_run=True,
        killer=killed.append,
    )

    assert [victim.pid for victim in victims] == [1]
    assert killed == []


def test_parser_builds_config_and_rejects_bad_values():
    parser = main.build_parser()
    parsed = parser.parse_args(
        ["--once", "--idle-seconds", "30", "--mem-threshold", "20", "--max-kills", "3"]
    )
    main.validate_args(parser, parsed)
    config = main.policy_config(parsed)

    assert config.idle_seconds == 30
    assert config.min_available_percent == 20
    assert config.max_kills == 3

    bad_delay = parser.parse_args(["--delay", "0"])
    with pytest.raises(SystemExit):
        main.validate_args(parser, bad_delay)

    bad_threshold = parser.parse_args(["--mem-threshold", "101"])
    with pytest.raises(SystemExit):
        main.validate_args(parser, bad_threshold)


def test_parser_includes_gui_flag():
    parser = main.build_parser()
    parsed = parser.parse_args(["--gui"])
    assert parsed.gui is True


def test_main_gui_flag_launches_gui_and_exits(monkeypatch):
    launched = []
    monkeypatch.setattr(
        main, "launch_gui", lambda: launched.append(True) or 0
    )

    with pytest.raises(SystemExit) as error:
        main.main(["--gui"])

    assert error.value.code == 0
    assert launched == [True]


def test_run_loop_once_does_not_sleep():
    process = gradle_snapshot()
    waited = []
    main.run_loop(
        args(once=True),
        PolicyConfig(idle_seconds=0),
        sampler=FakeSampler([process]),
        tracker=IdleTracker(),
        available_percent_fn=lambda: 5.0,
        killer=lambda pid: True,
        clock=lambda: 0.0,
        sleep=waited.append,
    )

    assert waited == []


def test_run_loop_respects_max_runtime():
    process = gradle_snapshot()
    clock = [0.0]
    slept = []
    scans = []
    sampler = FakeSampler([process])

    original_snapshot = sampler.snapshot

    def counting_snapshot(now=None):
        scans.append(now)
        return original_snapshot(now)

    sampler.snapshot = counting_snapshot

    def fake_sleep(seconds):
        slept.append(seconds)
        clock[0] += seconds

    main.run_loop(
        args(max_runtime=10.0, delay=30.0),
        PolicyConfig(idle_seconds=60),
        sampler=sampler,
        tracker=IdleTracker(),
        available_percent_fn=lambda: 100.0,
        killer=lambda pid: True,
        clock=lambda: clock[0],
        sleep=fake_sleep,
    )

    assert slept == [10.0]
    assert len(scans) == 1
