from concurrent.futures import ThreadPoolExecutor

from rebuttalflow.controller.project import Changes
from rebuttalflow.models.recon import ReferenceRecon


def test_writers_do_not_drop_updates(project):
    def add(i):
        key = f"REF-{i}"
        project.transact(
            "manual",
            lambda s: Changes(refs={key: ReferenceRecon(ref_id=key, query_title=key)}),
        )

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(add, range(4)))
    assert len(project.rebuild().refs) == 4
