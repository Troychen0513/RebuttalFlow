from typing import Literal

from pydantic import BaseModel


class Finding(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    rule: str
    level: Literal["PASS", "WARN", "FAIL"]
    target: str
    message: str


class AuditReport(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    findings: list[Finding]

    @property
    def passed(self) -> bool:
        return bool(self.findings) and all(f.level != "FAIL" for f in self.findings)
