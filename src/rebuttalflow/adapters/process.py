import os
import signal
import subprocess
import time
from collections.abc import Callable, Mapping
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory


def absolute_exec_path() -> str:
    return os.pathsep.join(p for p in os.get_exec_path() if os.path.isabs(p))


def environment(
    home: Path, prefixes: list[str], credentials: tuple[str, ...] = ()
) -> dict[str, str]:
    blocked = ("OPENREVIEW_", "GITHUB_", "GH_", *[p.upper() for p in prefixes])
    env = {
        k: os.environ[k]
        for k in ("LANG", "LC_ALL", *credentials)
        if k in os.environ and not k.upper().startswith(blocked)
    }
    env.update(
        PATH=absolute_exec_path(),
        HOME=str(home),
        TMPDIR=str(home),
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONNOUSERSITE="1",
        GIT_TERMINAL_PROMPT="0",
    )
    return env


def terminate_group(proc: subprocess.Popen[bytes]) -> None:
    pid = proc.pid
    try:
        os.killpg(pid, signal.SIGTERM)
        time.sleep(0.15)
        proc.poll()  # macOS can return EPERM when signalling a zombie-only group.
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def launch(
    argv: list[str],
    cwd: Path,
    archive: Path,
    timeout: float,
    *,
    prefixes: list[str],
    extra: Mapping[str, str],
    credentials: tuple[str, ...] = (),
    cancelled: Callable[[], bool] = lambda: False,
    started: Callable[[int], None] = lambda pid: None,
    stdin_path: Path | None = None,
) -> tuple[int | None, str]:
    with (
        TemporaryDirectory(prefix="rebuttal-worker-") as tmp,
        (archive / "stdout.log").open("xb") as out,
        (archive / "stderr.log").open("xb") as err,
        stdin_path.open("rb") if stdin_path else nullcontext(subprocess.DEVNULL) as inp,
    ):
        env = environment(Path(tmp), prefixes, credentials)
        env.update(extra)
        try:
            proc = subprocess.Popen(
                argv,
                cwd=cwd,
                env=env,
                stdin=inp,
                stdout=out,
                stderr=err,
                shell=False,
                start_new_session=True,
            )
        except OSError as exc:
            err.write(str(exc).encode())
            return None, "failed"
        deadline = time.monotonic() + timeout
        outcome = "failed"
        try:
            started(proc.pid)
            while proc.poll() is None:
                if cancelled():
                    outcome = "aborted"
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    outcome = "timed_out"
                    break
                try:
                    proc.wait(timeout=min(remaining, 0.1))
                except subprocess.TimeoutExpired:
                    continue
            else:
                outcome = "succeeded" if proc.returncode == 0 else "failed"
        finally:
            terminate_group(proc)  # Descendants may outlive even a successful leader.
            proc.wait()
            for stream in (out, err):
                stream.flush()
                os.fsync(stream.fileno())
        return proc.returncode, outcome
