from pathlib import Path
from typing import TypeVar

import yaml
from pydantic import BaseModel

from rebuttalflow.controller.project import StateError
from rebuttalflow.models.issue import TriageProposal

M = TypeVar("M", bound=BaseModel)


def proposal(path: Path, schema: type[M]) -> M:
    if path.suffix.lower() == ".json":
        return schema.model_validate_json(path.read_bytes())
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (yaml.YAMLError, ValueError) as exc:
        raise StateError(
            "invalid_yaml",
            str(path),
            "Malformed YAML proposal",
            "Correct the file and retry.",
            2,
        ) from exc
    return schema.model_validate(data)


def load_triage(path: Path) -> TriageProposal:
    return proposal(path, TriageProposal)
