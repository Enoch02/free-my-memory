# Free My Memory!!!

Free My Memory stops idle Gradle and Kotlin daemons to save memory while you use Android Studio. It has a CLI and a PyQt6 GUI.

## How it works

- It checks Java processes at a set interval.
- It selects only `GradleDaemon` and `KotlinCompileDaemon` processes.
- It skips Android Studio, its own process, and its parent processes.
- It stops a daemon only after the daemon stays idle for a set time.
- It stops daemons only when available memory is below a set percentage.
- It stops the largest idle daemon first.
- It sends `SIGTERM` first. It sends `SIGKILL` if the daemon does not exit.

## Install

Install the package:

```sh
pip install free-my-memory
```

For the GUI, install the optional extra:

```sh
pip install "free-my-memory[gui]"
```

For development, install in editable mode:

```sh
pip install -e ".[gui]"
```

## CLI usage

Run the CLI:

```sh
fmm
```

You can also run it as a module:

```sh
python3 -m fmm_cli
```

Stop idle daemons only when memory is low:

```sh
fmm --mem-threshold 15 --idle-seconds 60 --delay 5
```

Check the result without stopping processes:

```sh
fmm --once --dry-run --verbose
```

Run for one hour:

```sh
fmm --max-runtime 3600
```

### Options

| Option | Default | Description |
| --- | --- | --- |
| `--delay`, `-d` | `5` | Seconds between scans. The value must be greater than 0. |
| `--idle-seconds` | `60` | Seconds a daemon must stay idle before it can stop. The value must be 0 or greater. |
| `--mem-threshold` | `15` | Lowest available memory percentage that allows a stop. The value must be between 0 and 100. |
| `--max-kills` | `1` | Maximum daemons to stop in one scan. The value must be at least 1. |
| `--once` | off | Run one scan and exit. |
| `--max-runtime` | no limit | Stop after this many seconds. The value must be greater than 0. |
| `--dry-run` | off | Log selected daemons without stopping them. |
| `--verbose`, `-v` | off | Show debug logs for each scan. |
| `--gui`, `-g` | off | Start the PyQt6 GUI. |

## GUI usage

Start the GUI:

```sh
fmm --gui
```

The GUI has the same scan options as the CLI. Set the values and select the checkboxes. Select **Start** to run the scan loop. Select **Stop** to end it.

Leave **Max runtime** blank for no limit. The GUI shows process output in the log panel. Select **Verbose logging** to show one debug line for each scan.

## Tests

Run the test suite:

```sh
python3 -m pytest tests
```
