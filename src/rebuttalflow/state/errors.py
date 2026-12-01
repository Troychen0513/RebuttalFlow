from pydantic import ValidationError


class StateError(Exception):
    """A stable error code, location, and recovery action for CLI/library callers."""

    def __init__(
        self, code: str, path: str, reason: str, suggestion: str, exit_code: int = 1
    ):
        self.code = code
        self.path = path
        self.reason = reason
        self.suggestion = suggestion
        self.exit_code = exit_code
        super().__init__(f"{path}: {reason}. {suggestion}")

    def diagnostic(self) -> dict[str, str]:
        return {
            "code": self.code,
            "path": self.path,
            "reason": self.reason,
            "suggestion": self.suggestion,
        }


def check_version(actual: int, expected: int, key: str) -> None:
    if actual != expected:
        raise StateError(
            "version_conflict",
            key,
            f"Expected version {expected}, current version {actual}",
            "Reload the record and reconsider the change.",
            3,
        )


def invalid_schema(error: ValidationError, path: str) -> StateError:
    # Never echo raw config values (especially credentials in rejected fields).
    details = error.errors(
        include_input=False, include_url=False, include_context=False
    )
    locations = [".".join(map(str, d["loc"])) for d in details]
    return StateError(
        "invalid_schema",
        ".".join(filter(None, [path, locations[0]])),
        "; ".join(f"{loc or path}: {d['msg']}" for loc, d in zip(locations, details)),
        "Correct the indicated fields and retry.",
        2,
    )
