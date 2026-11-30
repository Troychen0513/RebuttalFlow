import json
from dataclasses import dataclass
from typing import Annotated

import typer
from pydantic_core import to_jsonable_python

from rebuttalflow.controller.project import Project

Required = Annotated[str, typer.Option()]


@dataclass
class Options:
    project: Project
    json: bool
    dry_run: bool

    def emit(self, value: object) -> None:
        typer.echo(
            json.dumps(
                to_jsonable_python(value),
                ensure_ascii=False,
                indent=None if self.json else 2,
            )
        )
