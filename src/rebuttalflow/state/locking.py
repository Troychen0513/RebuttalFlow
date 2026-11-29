from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from filelock import FileLock, Timeout

from rebuttalflow.state.errors import StateError


@contextmanager
def locked(path: Path, timeout: float) -> Iterator[None]:
    try:
        with FileLock(path, timeout=timeout):
            yield
    except Timeout as exc:
        raise StateError(
            "lock_timeout",
            str(path),
            f"Lock not acquired within {timeout:g}s",
            "Retry when the current writer has finished; do not remove the lock file.",
            3,
        ) from exc
