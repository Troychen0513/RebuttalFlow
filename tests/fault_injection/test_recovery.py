from concurrent.futures import ThreadPoolExecutor

from rebuttalflow.controller.project import Changes, Project
from rebuttalflow.models.recon import ReferenceRecon


def test_writers_do_not_drop_updates(tmp_path):
    # Competing writers should have the same time to acquire the lock as normal clients.
    project = Project(tmp_path)
    project.init()

    def add(i):
        key = f"REF-{i}"
        project.transact(
            "manual",
            lambda s: Changes(refs={key: ReferenceRecon(ref_id=key, query_title=key)}),
        )

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(add, range(4)))
    assert set(project.rebuild().refs) == {f"REF-{i}" for i in range(4)}
