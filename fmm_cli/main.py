import argparse
import logging
import sys
import time

from .policy import IdleTracker, PolicyConfig, ProcessSnapshot, choose_victims
from .processes import (
    ProcessSampler,
    available_memory_percent,
    protected_pids,
    terminate_process_tree,
)

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Automagically kill idle Gradle and Kotlin daemons "
            "while using Android Studio on a low memory PC."
        )
    )

    parser.add_argument(
        "--delay",
        "-d",
        type=float,
        default=5.0,
        help="Seconds between process scans (default: 5)",
    )

    parser.add_argument(
        "--idle-seconds",
        type=float,
        default=60.0,
        help="Seconds a daemon must stay idle before it can be stopped (default: 60)",
    )

    parser.add_argument(
        "--mem-threshold",
        type=float,
        default=15.0,
        help=(
            "Only stop daemons when available memory is below this "
            "percentage (default: 15)"
        ),
    )

    parser.add_argument(
        "--max-kills",
        type=int,
        default=1,
        help="Maximum daemons to stop per scan (default: 1)",
    )

    parser.add_argument(
        "--once",
        action="store_true",
        help="Run one scan and exit",
    )

    parser.add_argument(
        "--max-runtime",
        type=float,
        default=None,
        help="Stop after this many seconds",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Log victims without stopping them",
    )

    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable debug logging",
    )

    parser.add_argument(
        "--gui",
        "-g",
        action="store_true",
        help="Launch the PyQt6 GUI (requires PyQt6)",
    )

    return parser


def validate_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if args.delay <= 0:
        parser.error("--delay must be greater than 0")

    if args.idle_seconds < 0:
        parser.error("--idle-seconds must be 0 or greater")

    if not 0 <= args.mem_threshold <= 100:
        parser.error("--mem-threshold must be between 0 and 100")

    if args.max_kills < 1:
        parser.error("--max-kills must be at least 1")

    if args.max_runtime is not None and args.max_runtime <= 0:
        parser.error("--max-runtime must be greater than 0")


def policy_config(args: argparse.Namespace) -> PolicyConfig:
    return PolicyConfig(
        idle_seconds=args.idle_seconds,
        min_available_percent=args.mem_threshold,
        max_kills=args.max_kills,
    )


def scan_once(
    sampler: ProcessSampler,
    tracker: IdleTracker,
    config: PolicyConfig,
    now: float,
    available_percent: float,
    *,
    dry_run: bool = False,
    killer=terminate_process_tree,
) -> list[ProcessSnapshot]:
    snapshots = sampler.snapshot(now=now)
    logger.debug(
        "Scanned %d processes; available memory %.1f%%",
        len(snapshots),
        available_percent,
    )
    tracker.update(snapshots, now=now, busy_cpu_percent=config.busy_cpu_percent)
    victims = choose_victims(snapshots, tracker, config, now, available_percent)

    for victim in victims:
        rss_mib = victim.rss / (1024 * 1024)

        if dry_run:
            logger.info("Would stop pid %s (%.0f MiB)", victim.pid, rss_mib)
        elif killer(victim.pid):
            logger.info("Stopped pid %s (%.0f MiB)", victim.pid, rss_mib)
        else:
            logger.warning("Pid %s exited before it could be stopped", victim.pid)

    return victims


def run_loop(
    args: argparse.Namespace,
    config: PolicyConfig,
    *,
    sampler: ProcessSampler | None = None,
    tracker: IdleTracker | None = None,
    killer=terminate_process_tree,
    available_percent_fn=available_memory_percent,
    clock=time.monotonic,
    sleep=time.sleep,
) -> None:
    if sampler is None:
        sampler = ProcessSampler(excluded_pids=protected_pids())

    if tracker is None:
        tracker = IdleTracker()

    started = clock()

    while True:
        now = clock()

        if args.max_runtime is not None and now - started >= args.max_runtime:
            logger.info("Reached max runtime (%.0fs), stopping", args.max_runtime)
            return

        scan_once(
            sampler,
            tracker,
            config,
            now,
            available_percent_fn(),
            dry_run=args.dry_run,
            killer=killer,
        )

        if args.once:
            return
        if args.max_runtime is not None:
            remaining = args.max_runtime - (clock() - started)

            if remaining <= 0:
                logger.info("Reached max runtime (%.0fs), stopping", args.max_runtime)
                return

            sleep(min(args.delay, remaining))
        else:
            sleep(args.delay)


def launch_gui() -> int:
    try:
        from .gui import run_gui
    except ImportError as error:
        print(
            f"Unable to launch GUI: {error}. Install PyQt6 to use --gui.",
            file=sys.stderr,
        )
        return 1
    return run_gui()


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.gui:
        raise SystemExit(launch_gui())

    validate_args(parser, args)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )

    run_loop(args, policy_config(args))


def run() -> None:
    try:
        main()
    except KeyboardInterrupt:
        print("\nProgram has ended")


if __name__ == "__main__":
    run()
