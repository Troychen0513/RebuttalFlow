from test_models import TASK

from rebuttalflow.inner_loop.protocol import protocol_hash
from rebuttalflow.models.task import TaskSpec


def test_hash_binds_semantics_not_runtime_or_key_order():
    t = TaskSpec.model_validate(TASK)
    assert protocol_hash(t) == protocol_hash(
        TaskSpec.model_validate(dict(reversed(list(TASK.items()))))
    )
    assert protocol_hash(t) == protocol_hash(
        t.model_copy(update={"worktree_path": "/tmp/elsewhere"})
    )
    assert protocol_hash(t) != protocol_hash(
        t.model_copy(update={"hypothesis": "A different hypothesis"})
    )
