from dataclasses import dataclass


def _format_number(value: float) -> str:
    return format(value, "g")


@dataclass(frozen=True)
class LaunchOptions:
    delay: float = 5.0
    idle_seconds: float = 60.0
    mem_threshold: float = 15.0
    max_kills: int = 1
    max_runtime: float | None = None
    once: bool = False
    dry_run: bool = False
    verbose: bool = False

    def validate(self) -> None:
        if self.delay <= 0:
            raise ValueError("Delay must be greater than 0")
        if self.idle_seconds < 0:
            raise ValueError("Idle seconds must be 0 or greater")
        if not 0 <= self.mem_threshold <= 100:
            raise ValueError("Memory threshold must be between 0 and 100")
        if self.max_kills < 1:
            raise ValueError("Max kills must be at least 1")
        if self.max_runtime is not None and self.max_runtime <= 0:
            raise ValueError("Max runtime must be greater than 0")

    def to_cli_args(self) -> list[str]:
        self.validate()
        args = [
            "--delay",
            _format_number(self.delay),
            "--idle-seconds",
            _format_number(self.idle_seconds),
            "--mem-threshold",
            _format_number(self.mem_threshold),
            "--max-kills",
            str(self.max_kills),
        ]
        if self.max_runtime is not None:
            args.extend(["--max-runtime", _format_number(self.max_runtime)])
        if self.once:
            args.append("--once")
        if self.dry_run:
            args.append("--dry-run")
        if self.verbose:
            args.append("--verbose")
        return args
