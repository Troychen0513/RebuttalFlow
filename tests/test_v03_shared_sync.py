from pathlib import Path

from rebuttalflow.orchestrator.native import WorkspaceTools


def test_sync_uses_one_result_snapshot_across_bindings(project, tmp_path, monkeypatch):
    t = WorkspaceTools(project)
    source = tmp_path / "results.json"
    source.write_text('{"gain": 10}', encoding="utf-8")
    t.bind_metric("M1", source.name, [])
    t.bind_metric("M2", source.name, [])
    t.save_draft("common", "{{metric:M1.gain}} and {{metric:M2.gain}}")
    source.write_text('{"gain": 11}', encoding="utf-8")
    original = Path.read_bytes
    reads = []

    def read_then_refresh_file(path):
        raw = original(path)
        if path == source:
            reads.append(path)
            if len(reads) == 1:
                source.write_text('{"gain": 12}', encoding="utf-8")
        return raw

    monkeypatch.setattr(Path, "read_bytes", read_then_refresh_file)
    assert set(t.sync_metrics()["changes"]) == {"M1", "M2"}
    assert reads == [source]
    saved = project.rebuild()
    assert saved.drafts["common"].rendered_text == "11 and 11"
    assert saved.metrics["M1"].source_sha256 == saved.metrics["M2"].source_sha256
    assert t.sync_metrics()["updated_drafts"] == ["common"]
    assert reads == [source, source]
    assert project.rebuild().drafts["common"].rendered_text == "12 and 12"
