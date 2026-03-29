"""Tests for migration/stored_proc_migrator.py — TsqlObject, MigrationTask, MigrationBatch."""

import pytest

from migration.stored_proc_migrator import (
    MigrationBatch,
    MigrationComplexity,
    MigrationStatus,
    MigrationTask,
    TargetPlatform,
    TsqlObject,
    TsqlObjectType,
)


# ---------------------------------------------------------------------------
# TsqlObject
# ---------------------------------------------------------------------------


@pytest.fixture
def low_complexity_view():
    return TsqlObject(
        object_name="vw_customer_summary",
        object_type=TsqlObjectType.VIEW,
        line_count=30,
        complexity=MigrationComplexity.LOW,
    )


@pytest.fixture
def high_complexity_proc():
    return TsqlObject(
        object_name="sp_process_orders",
        object_type=TsqlObjectType.STORED_PROCEDURE,
        line_count=450,
        complexity=MigrationComplexity.HIGH,
        dependent_object_names=["vw_customer_summary", "fn_get_discount"],
    )


def test_tsql_object_has_dependencies(high_complexity_proc):
    assert high_complexity_proc.has_dependencies is True


def test_tsql_object_no_dependencies(low_complexity_view):
    assert low_complexity_view.has_dependencies is False


def test_tsql_object_is_stored_procedure(high_complexity_proc):
    assert high_complexity_proc.is_stored_procedure is True


def test_tsql_object_is_view(low_complexity_view):
    assert low_complexity_view.is_view is True


def test_tsql_object_is_not_function(high_complexity_proc):
    assert high_complexity_proc.is_function is False


def test_tsql_object_is_high_complexity(high_complexity_proc):
    assert high_complexity_proc.is_high_complexity is True


def test_tsql_object_low_complexity_not_high(low_complexity_view):
    assert low_complexity_view.is_high_complexity is False


def test_tsql_object_complexity_score_low():
    obj = TsqlObject("fn_test", TsqlObjectType.FUNCTION, 10, MigrationComplexity.LOW)
    assert obj.complexity_score == 1


def test_tsql_object_complexity_score_critical():
    obj = TsqlObject("sp_critical", TsqlObjectType.STORED_PROCEDURE, 800, MigrationComplexity.CRITICAL)
    assert obj.complexity_score == 4


# ---------------------------------------------------------------------------
# MigrationTask — lifecycle
# ---------------------------------------------------------------------------


@pytest.fixture
def pending_task(low_complexity_view):
    return MigrationTask(
        task_id="t001",
        tsql_object=low_complexity_view,
        target_platform=TargetPlatform.DBT_MODEL,
    )


@pytest.fixture
def proc_task(high_complexity_proc):
    return MigrationTask(
        task_id="t002",
        tsql_object=high_complexity_proc,
        target_platform=TargetPlatform.DATABRICKS_SQL,
    )


def test_task_initial_status_is_pending(pending_task):
    assert pending_task.status == MigrationStatus.PENDING


def test_task_start_sets_in_progress(pending_task):
    pending_task.start()
    assert pending_task.status == MigrationStatus.IN_PROGRESS


def test_task_complete_sets_migrated(pending_task):
    pending_task.start()
    pending_task.complete(rows_validated=5000)
    assert pending_task.status == MigrationStatus.MIGRATED
    assert pending_task.rows_validated == 5000


def test_task_fail_sets_failed(pending_task):
    pending_task.start()
    pending_task.fail()
    assert pending_task.status == MigrationStatus.FAILED


def test_task_validate_sets_validated_with_accuracy(pending_task):
    pending_task.start()
    pending_task.complete()
    pending_task.validate(accuracy_pct=99.7)
    assert pending_task.status == MigrationStatus.VALIDATED
    assert pending_task.accuracy_pct == pytest.approx(99.7)


# ---------------------------------------------------------------------------
# MigrationTask — properties
# ---------------------------------------------------------------------------


def test_task_is_complete_after_migrated(pending_task):
    pending_task.start()
    pending_task.complete()
    assert pending_task.is_complete is True


def test_task_is_complete_after_validated(pending_task):
    pending_task.start()
    pending_task.complete()
    pending_task.validate(accuracy_pct=99.5)
    assert pending_task.is_complete is True


def test_task_is_not_complete_when_pending(pending_task):
    assert pending_task.is_complete is False


def test_task_is_validated(pending_task):
    pending_task.start()
    pending_task.complete()
    pending_task.validate(99.9)
    assert pending_task.is_validated is True


def test_task_is_failed(pending_task):
    pending_task.start()
    pending_task.fail()
    assert pending_task.is_failed is True


def test_task_accuracy_above_threshold_passes(pending_task):
    pending_task.validate(99.8)
    assert pending_task.accuracy_above_threshold(99.0) is True


def test_task_accuracy_below_threshold_fails(pending_task):
    pending_task.validate(95.0)
    assert pending_task.accuracy_above_threshold(99.0) is False


def test_task_accuracy_above_threshold_none_returns_false(pending_task):
    assert pending_task.accuracy_above_threshold() is False


def test_task_is_dbt_target(pending_task):
    assert pending_task.is_dbt_target is True


def test_task_is_databricks_sql_target(proc_task):
    assert proc_task.is_databricks_sql_target is True


def test_task_is_not_dbt_target(proc_task):
    assert proc_task.is_dbt_target is False


# ---------------------------------------------------------------------------
# MigrationBatch
# ---------------------------------------------------------------------------


@pytest.fixture
def populated_batch(low_complexity_view, high_complexity_proc):
    batch = MigrationBatch(batch_id="batch_001")
    t_low = MigrationTask("t001", low_complexity_view, TargetPlatform.DBT_MODEL)
    t_med = MigrationTask(
        "t002",
        TsqlObject("fn_calc", TsqlObjectType.FUNCTION, 80, MigrationComplexity.MEDIUM),
        TargetPlatform.DATABRICKS_SQL,
    )
    t_high = MigrationTask("t003", high_complexity_proc, TargetPlatform.DATABRICKS_SQL)
    batch.add_task(t_low)
    batch.add_task(t_med)
    batch.add_task(t_high)
    return batch


def test_batch_add_task(populated_batch):
    assert len(populated_batch.tasks) == 3


def test_batch_add_duplicate_task_raises(populated_batch, low_complexity_view):
    with pytest.raises(ValueError, match="Duplicate task_id"):
        populated_batch.add_task(
            MigrationTask("t001", low_complexity_view, TargetPlatform.DBT_MODEL)
        )


def test_batch_get_task(populated_batch):
    task = populated_batch.get_task("t001")
    assert task is not None
    assert task.task_id == "t001"


def test_batch_get_task_missing_returns_none(populated_batch):
    assert populated_batch.get_task("nonexistent") is None


def test_batch_execution_order_by_complexity(populated_batch):
    order = populated_batch.get_execution_order()
    # Wave 0: LOW, Wave 1: MEDIUM, Wave 2: HIGH
    assert order[0][0].tsql_object.complexity == MigrationComplexity.LOW
    assert order[1][0].tsql_object.complexity == MigrationComplexity.MEDIUM
    assert order[2][0].tsql_object.complexity == MigrationComplexity.HIGH


def test_batch_get_dbt_targets(populated_batch):
    dbt = populated_batch.get_dbt_targets()
    assert len(dbt) == 1
    assert dbt[0].task_id == "t001"


def test_batch_get_validated_tasks(populated_batch):
    t = populated_batch.get_task("t001")
    t.start()
    t.complete()
    t.validate(99.5)
    assert len(populated_batch.get_validated_tasks()) == 1


def test_batch_get_failed_tasks(populated_batch):
    populated_batch.get_task("t003").fail()
    assert len(populated_batch.get_failed_tasks()) == 1


def test_batch_high_complexity_count(populated_batch):
    assert populated_batch.high_complexity_count == 1


def test_batch_validation_rate_all_validated(populated_batch):
    for t in populated_batch.tasks:
        t.start()
        t.complete()
        t.validate(99.0)
    assert populated_batch.validation_rate == pytest.approx(1.0)


def test_batch_validation_rate_partial(populated_batch):
    t = populated_batch.get_task("t001")
    t.start()
    t.complete()
    t.validate(99.5)
    # only 1 of 1 complete tasks validated
    assert populated_batch.validation_rate == pytest.approx(1.0)


def test_batch_validation_rate_zero_when_no_complete():
    batch = MigrationBatch("empty")
    obj = TsqlObject("sp_x", TsqlObjectType.STORED_PROCEDURE, 100, MigrationComplexity.MEDIUM)
    batch.add_task(MigrationTask("t1", obj, TargetPlatform.DATABRICKS_SQL))
    assert batch.validation_rate == 0.0


def test_batch_average_accuracy(populated_batch):
    for i, t in enumerate(populated_batch.tasks):
        t.validate(accuracy_pct=99.0 + i * 0.5)
    avg = populated_batch.average_accuracy
    assert avg is not None
    assert avg == pytest.approx((99.0 + 99.5 + 100.0) / 3)


def test_batch_average_accuracy_none_when_no_validated():
    batch = MigrationBatch("b2")
    obj = TsqlObject("sp_y", TsqlObjectType.STORED_PROCEDURE, 50, MigrationComplexity.LOW)
    batch.add_task(MigrationTask("t1", obj, TargetPlatform.DBT_MODEL))
    assert batch.average_accuracy is None


def test_batch_summary_keys(populated_batch):
    s = populated_batch.summary
    assert s["total_tasks"] == 3
    assert "validated" in s
    assert "high_complexity" in s
    assert "dbt_targets" in s
