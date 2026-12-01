"""Check actual imports, including local, relative and 'from package import module'."""

import ast
import re
import sys
from graphlib import TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2] / "src/rebuttalflow"
ALLOWED = {
    "models": set(),
    "state": {"state", "models"},
    "controller": {"controller", "state", "models"},
    "outer_loop": {"outer_loop", "controller", "models"},
    "inner_loop": {"inner_loop", "controller", "models"},
    "publisher": {"publisher", "controller", "models"},
    "adapters": {"adapters", "models"},
    "orchestrator": {
        "orchestrator",
        "controller",
        "models",
        "adapters",
        "outer_loop",
        "inner_loop",
    },
    "cli": {
        "cli",
        "controller",
        "orchestrator",
        "outer_loop",
        "inner_loop",
        "publisher",
    },
    "mcp": {"mcp", "controller", "orchestrator", "outer_loop", "inner_loop"},
}


def imports(node, package):
    if isinstance(node, ast.Import):
        return [a.name for a in node.names]
    if isinstance(node, ast.ImportFrom):
        base = resolve_name("." * node.level + (node.module or ""), package)
        return [f"{base}.{a.name}" for a in node.names]
    return []


def violations(source, package):
    layer = package.split(".")[1]
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if (
            layer == "models"
            and isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"open", "exec", "eval", "__import__"}
        ):
            yield f"line {node.lineno}: forbidden {node.func.id}"
        for name in imports(node, package):
            parts = name.split(".")
            if parts[0] == "rebuttalflow":
                if len(parts) < 2 or parts[1] not in ALLOWED[layer]:
                    yield f"line {node.lineno}: {layer} -> {name}"
            elif layer == "adapters" and parts[0] not in sys.stdlib_module_names:
                yield f"line {node.lineno}: forbidden adapter dependency {name}"
            elif layer == "models" and parts[0] not in {
                "__future__",
                "enum",
                "typing",
                "datetime",
                "decimal",
                "pydantic",
            }:
                yield f"line {node.lineno}: impure model dependency {name}"


def test_layer_dag():
    errors = []
    for path in sorted(ROOT.rglob("*.py")):
        if path == ROOT / "__init__.py":
            assert not any(
                isinstance(n, (ast.Import, ast.ImportFrom))
                for n in ast.walk(ast.parse(path.read_text()))
            )
            continue
        package = ".".join(path.relative_to(ROOT.parent).parent.parts)
        errors.extend(f"{path}: {msg}" for msg in violations(path.read_text(), package))
    assert not errors, "\n".join(errors)


def test_internal_modules_are_acyclic():
    modules = {}
    for path in ROOT.rglob("*.py"):
        parts = path.relative_to(ROOT.parent).with_suffix("").parts
        module = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
        modules[module] = path
    graph = TopologicalSorter()
    for module, path in modules.items():
        package = ".".join(path.relative_to(ROOT.parent).parent.parts)
        for node in ast.walk(ast.parse(path.read_text())):
            for imported in imports(node, package):
                # Imported names may be modules themselves or members of a module.
                dependency = (
                    imported if imported in modules else imported.rpartition(".")[0]
                )
                if dependency in modules:
                    graph.add(module, dependency)
    tuple(graph.static_order())  # raises CycleError with the offending import chain


def test_publisher_isolation_and_no_embedded_agent_entrypoint():
    assert not (ROOT / "mcp").exists()
    prohibited = {
        "post_note",
        "post_note_edit",
        "post_invitation",
        "post_group",
    }
    for path in ROOT.rglob("*.py"):
        relative = path.relative_to(ROOT).as_posix()
        package = ".".join(path.relative_to(ROOT.parent).parent.parts)
        for node in ast.walk(ast.parse(path.read_text())):
            if relative.startswith("cli/") and relative != "cli/publish_cmd.py":
                assert not any(
                    n.startswith("rebuttalflow.publisher")
                    for n in imports(node, package)
                )
            if isinstance(node, ast.Constant) and node.value in (
                "OPENREVIEW_PUBLISHER_TOKEN",
                "/notes/edits",
                "POST",
            ):
                assert relative == "publisher/transport.py"
            if isinstance(node, ast.Attribute):
                assert node.attr not in prohibited, (path, node.attr)
                if node.attr == "login_user":
                    assert relative == "outer_loop/ingestion/author.py"
            if relative not in {"outer_loop/ingestion/author.py", "cli/review_cmd.py"}:
                assert not any("ingestion.author" in n for n in imports(node, package))
            if isinstance(node, ast.Import | ast.ImportFrom):
                names = (
                    [a.name for a in node.names]
                    if isinstance(node, ast.Import)
                    else [node.module or ""]
                )
                assert not {n.split(".")[0] for n in names} & {
                    "openai",
                    "anthropic",
                    "langchain",
                    "crewai",
                }


@pytest.mark.parametrize(
    "package,source",
    [
        ("models", "from .issue import Issue"),
        ("models", "import subprocess"),
        ("models", "open('snap')"),
        ("state", "from .. import controller"),
        ("controller", "import rebuttalflow.cli.main as cli"),
        ("outer_loop.triage", "from ...inner_loop import runner"),
        ("inner_loop", "from rebuttalflow import publisher"),
        ("adapters", "from ..controller import project"),
        ("adapters", "import langchain"),
        ("orchestrator", "from ..publisher import submit"),
        ("inner_loop", "from ..adapters import launcher"),
        ("cli", "from ..state.snapshot import write"),
        ("mcp", "from rebuttalflow.publisher import submit"),
    ],
)
def test_checker_rejects_forbidden_imports(package, source):
    assert list(violations(source, "rebuttalflow." + package))


def test_architecture_doc_matches_package_layout():
    document = (ROOT.parents[1] / "docs/development/architecture.md").read_text(
        encoding="utf-8"
    )
    heading = "## 4. Python 工程目录结构规范\n"
    assert document.count(heading) == 1, "Missing or duplicated architecture section"
    section = document.split(heading, 1)[1].split("\n## ", 1)[0]
    trees = re.findall(r"```(?:text)?\n(RebuttalFlow/\n.*?)\n```", section, re.DOTALL)
    assert len(trees) == 1, "Expected one RebuttalFlow directory tree in section 4"

    parents: list[str] = []
    documented: set[Path] = set()
    for line in trees[0].splitlines()[1:]:
        match = re.fullmatch(r"((?:│   |    )*)(?:├── |└── )([^ #]+)(?:\s+#.*)?", line)
        assert match, f"Invalid directory tree line: {line}"
        depth = len(match[1]) // 4
        assert depth <= len(parents), f"Missing parent in directory tree: {line}"
        name = match[2]
        parents = parents[:depth]
        path = Path(*parents, name.rstrip("/"))
        if name.endswith("/"):
            parents.append(name.rstrip("/"))
        if not path.is_relative_to("src/rebuttalflow"):
            continue
        relative = path.relative_to("src/rebuttalflow")
        assert relative not in documented, f"Duplicate documented path: {relative}"
        documented.add(relative)
        actual = ROOT / relative
        assert actual.exists(), f"Documented path does not exist: {relative}"
        assert actual.is_dir() == name.endswith("/"), f"Wrong node type: {relative}"

    required = {
        path.relative_to(ROOT)
        for path in ROOT.iterdir()
        if path.is_dir() and path.name != "__pycache__"
    }
    for package in (
        "models",
        "state",
        "controller",
        "publisher",
        "adapters",
        "orchestrator",
        "cli",
    ):
        required.update(
            path.relative_to(ROOT)
            for path in (ROOT / package).glob("*.py")
            if path.name != "__init__.py"
        )
    missing = sorted(str(path) for path in required - documented)
    assert not missing, "Undocumented package paths: " + ", ".join(missing)
