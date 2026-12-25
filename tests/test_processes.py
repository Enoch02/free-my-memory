from types import SimpleNamespace

import psutil

from fmm_cli import processes
from fmm_cli.processes import ProcessSampler


def fake_process(
    pid: int,
    *,
    name: str = "java",
    cmdline: tuple[str, ...] = ("java",),
    rss: int = 1000,
    create_time: float = 10.0,
    cpu_total: float = 0.0,
    status: str = psutil.STATUS_SLEEPING,
):
    return SimpleNamespace(
        info={
            "pid": pid,
            "name": name,
            "cmdline": list(cmdline),
            "memory_info": SimpleNamespace(rss=rss),
            "create_time": create_time,
            "cpu_times": SimpleNamespace(user=cpu_total, system=0.0),
            "status": status,
        }
    )


def test_snapshot_computes_cpu_from_deltas(monkeypatch):
    samples = [
        [fake_process(1, cpu_total=1.0)],
        [fake_process(1, cpu_total=2.0)],
    ]
    monkeypatch.setattr(
        processes.psutil, "process_iter", lambda **kwargs: samples.pop(0)
    )
    sampler = ProcessSampler()

    first = sampler.snapshot(now=10.0)
    second = sampler.snapshot(now=12.0)

    assert first[0].cpu_percent == 0.0
    assert second[0].cpu_percent == 50.0


def test_snapshot_skips_excluded_zombies_and_resets_reused_pid(monkeypatch):
    samples = [
        [
            fake_process(1, cpu_total=1.0),
            fake_process(2, cpu_total=5.0),
            fake_process(3, status=psutil.STATUS_ZOMBIE, cpu_total=5.0),
        ],
        [fake_process(1, create_time=99.0, cpu_total=50.0)],
    ]
    monkeypatch.setattr(
        processes.psutil, "process_iter", lambda **kwargs: samples.pop(0)
    )
    sampler = ProcessSampler(excluded_pids={2})

    first = sampler.snapshot(now=10.0)
    second = sampler.snapshot(now=11.0)

    assert [item.pid for item in first] == [1]
    assert first[0].cmdline == ("java",)
    assert first[0].rss == 1000
    assert [item.pid for item in second] == [1]
    assert second[0].cpu_percent == 0.0


def test_process_missing_for_a_scan_loses_cpu_history(monkeypatch):
    samples = [
        [fake_process(1, cpu_total=1.0)],
        [],
        [fake_process(1, cpu_total=10.0)],
    ]
    monkeypatch.setattr(
        processes.psutil, "process_iter", lambda **kwargs: samples.pop(0)
    )
    sampler = ProcessSampler()

    sampler.snapshot(now=10.0)
    sampler.snapshot(now=11.0)
    third = sampler.snapshot(now=12.0)

    assert third[0].cpu_percent == 0.0


def test_available_memory_percent(monkeypatch):
    monkeypatch.setattr(
        processes.psutil,
        "virtual_memory",
        lambda: SimpleNamespace(total=100, available=25),
    )
    assert processes.available_memory_percent() == 25.0

    monkeypatch.setattr(
        processes.psutil,
        "virtual_memory",
        lambda: SimpleNamespace(total=0, available=0),
    )
    assert processes.available_memory_percent() == 100.0


def test_protected_pids_includes_self_and_ancestors(monkeypatch):
    parent = SimpleNamespace(pid=50, parent=lambda: None)
    child = SimpleNamespace(pid=100, parent=lambda: parent)
    monkeypatch.setattr(
        processes.psutil, "Process", lambda pid: child
    )
    monkeypatch.setattr(processes.os, "getpid", lambda: 100)

    assert processes.protected_pids() == {100, 50}


class FakeTarget:
    def __init__(self, name):
        self.name = name
        self.events = []

    def terminate(self):
        self.events.append("terminate")

    def kill(self):
        self.events.append("kill")


def test_terminate_process_tree_terminates_then_kills_survivors(monkeypatch):
    root = FakeTarget("root")
    child = FakeTarget("child")
    child_holder = SimpleNamespace(children=lambda recursive=True: [child])
    root.children = child_holder.children
    monkeypatch.setattr(processes.psutil, "Process", lambda pid: root)
    waits = iter([([root], [child]), ([child], [])])
    calls = []

    def wait_procs(targets, timeout):
        calls.append((targets, timeout))
        return next(waits)

    monkeypatch.setattr(processes.psutil, "wait_procs", wait_procs)

    assert processes.terminate_process_tree(1, timeout=2.0) is True
    assert root.events == ["terminate"]
    assert child.events == ["terminate", "kill"]
    assert calls[0][1] == 2.0


def test_terminate_process_tree_missing_process(monkeypatch):
    def missing(pid):
        raise psutil.NoSuchProcess(pid)

    monkeypatch.setattr(processes.psutil, "Process", missing)
    assert processes.terminate_process_tree(999) is False
