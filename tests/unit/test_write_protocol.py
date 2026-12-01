import pytest

from rebuttalflow.controller.project import Changes
from rebuttalflow.models.recon import ReferenceRecon


def test_log_is_durable_before_projection(project, monkeypatch):
    ws = project.workspace
    old = ws.log.read_bytes()

    def crash(*args):
        raise OSError("injected crash")

    with monkeypatch.context() as m:
        m.setattr("rebuttalflow.controller.project.materialize", crash)
        with pytest.raises(OSError, match="crash"):
            project.transact(
                "manual",
                lambda _: Changes(
                    refs={
                        "REF-01": ReferenceRecon(ref_id="REF-01", query_title="paper")
                    }
                ),
            )
    assert ws.log.read_bytes().startswith(old)
    assert "REF-01" in project.rebuild().refs
