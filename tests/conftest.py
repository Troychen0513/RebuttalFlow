import pytest

from rebuttalflow.controller.issue_ctrl import Issues
from rebuttalflow.controller.project import Project


@pytest.fixture
def project(tmp_path):
    result = Project(tmp_path, lock_timeout=0.25)
    result.init()
    return result


@pytest.fixture
def issue_data():
    return {
        "id": "R2-W1",
        "review_id": "reviewer_2",
        "source_note_id": "note1",
        "original_quote": "  Where are the results?  ",
        "summary": "Results",
        "concern": "Missing baseline",
        "type": "empirical",
        "cluster": "scaling",
    }


@pytest.fixture
def issues(project, issue_data):
    ctrl = Issues(project)
    ctrl.create(issue_data, actor="agent:planner", reason="Imported reviewer concern")
    return ctrl
