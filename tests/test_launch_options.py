import pytest

from fmm_cli import main
from fmm_cli.launch_options import LaunchOptions


def test_launch_options_cover_every_cli_scan_setting():
    parser = main.build_parser()
    cli_dests = {
        action.dest
        for action in parser._actions
        if action.dest not in {"help", "gui"}
    }

    assert cli_dests == set(LaunchOptions.__dataclass_fields__)


def test_launch_options_round_trip_through_cli_parser():
    parser = main.build_parser()
    options = LaunchOptions(
        delay=2.5,
        idle_seconds=30.0,
        mem_threshold=20.0,
        max_kills=4,
        max_runtime=120.0,
        once=True,
        dry_run=True,
        verbose=True,
    )

    parsed = parser.parse_args(options.to_cli_args())
    main.validate_args(parser, parsed)

    assert parsed.delay == 2.5
    assert parsed.idle_seconds == 30.0
    assert parsed.mem_threshold == 20.0
    assert parsed.max_kills == 4
    assert parsed.max_runtime == 120.0
    assert parsed.once is True
    assert parsed.dry_run is True
    assert parsed.verbose is True


def test_launch_options_defaults_omit_optional_flags():
    parser = main.build_parser()
    parsed = parser.parse_args(LaunchOptions().to_cli_args())

    assert parsed.delay == 5.0
    assert parsed.idle_seconds == 60.0
    assert parsed.mem_threshold == 15.0
    assert parsed.max_kills == 1
    assert parsed.max_runtime is None
    assert parsed.once is False
    assert parsed.dry_run is False
    assert parsed.verbose is False


@pytest.mark.parametrize(
    "options",
    [
        LaunchOptions(delay=0),
        LaunchOptions(idle_seconds=-1),
        LaunchOptions(mem_threshold=-0.1),
        LaunchOptions(mem_threshold=100.1),
        LaunchOptions(max_kills=0),
        LaunchOptions(max_runtime=0),
    ],
)
def test_launch_options_reject_invalid_settings(options):
    with pytest.raises(ValueError):
        options.to_cli_args()
