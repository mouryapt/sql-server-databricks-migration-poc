"""Tests for reporting/ssrs_uplift_tracker.py — ReportDataset, ReportMigration, UpliftProgramme."""

import pytest

from reporting.ssrs_uplift_tracker import (
    QueryComplexity,
    ReportDataset,
    ReportMigration,
    ReportSourceType,
    ReportTargetPlatform,
    UpliftProgramme,
    UpliftStatus,
)


# ---------------------------------------------------------------------------
# ReportDataset
# ---------------------------------------------------------------------------


@pytest.fixture
def simple_dataset():
    return ReportDataset(
        dataset_id="ds_001",
        source_query_complexity=QueryComplexity.LOW,
        row_count=10_000,
    )


@pytest.fixture
def complex_dataset():
    return ReportDataset(
        dataset_id="ds_002",
        source_query_complexity=QueryComplexity.HIGH,
        row_count=5_000_000,
        uses_stored_proc=True,
        avg_query_seconds=45.0,
    )


def test_dataset_is_complex_query(complex_dataset):
    assert complex_dataset.is_complex_query is True


def test_dataset_is_not_complex_query(simple_dataset):
    assert simple_dataset.is_complex_query is False


def test_dataset_requires_optimization_complex(complex_dataset):
    assert complex_dataset.requires_optimization is True


def test_dataset_requires_optimization_uses_stored_proc():
    ds = ReportDataset("ds_sp", QueryComplexity.MEDIUM, 50_000, uses_stored_proc=True)
    assert ds.requires_optimization is True


def test_dataset_does_not_require_optimization(simple_dataset):
    assert simple_dataset.requires_optimization is False


def test_dataset_is_large_dataset(complex_dataset):
    assert complex_dataset.is_large_dataset is True


def test_dataset_is_not_large_dataset(simple_dataset):
    assert simple_dataset.is_large_dataset is False


def test_dataset_has_baseline_timing(complex_dataset):
    assert complex_dataset.has_baseline_timing is True


def test_dataset_no_baseline_timing(simple_dataset):
    assert simple_dataset.has_baseline_timing is False


# ---------------------------------------------------------------------------
# ReportMigration — lifecycle
# ---------------------------------------------------------------------------


@pytest.fixture
def ssrs_migration(simple_dataset):
    return ReportMigration(
        report_id="r001",
        report_name="Monthly Sales Report",
        source_type=ReportSourceType.SSRS,
        target_platform=ReportTargetPlatform.DATABRICKS_SQL,
        dataset=simple_dataset,
    )


@pytest.fixture
def tableau_migration(complex_dataset):
    return ReportMigration(
        report_id="r002",
        report_name="Executive Dashboard",
        source_type=ReportSourceType.TABLEAU,
        target_platform=ReportTargetPlatform.TABLEAU_CLOUD,
        dataset=complex_dataset,
    )


def test_migration_initial_status_pending(ssrs_migration):
    assert ssrs_migration.status == UpliftStatus.PENDING


def test_migration_start_sets_in_progress(ssrs_migration):
    ssrs_migration.start()
    assert ssrs_migration.status == UpliftStatus.IN_PROGRESS


def test_migration_complete_sets_migrated(ssrs_migration):
    ssrs_migration.start()
    ssrs_migration.complete(performance_improvement_pct=40.0)
    assert ssrs_migration.status == UpliftStatus.MIGRATED
    assert ssrs_migration.performance_improvement_pct == pytest.approx(40.0)


def test_migration_fail_sets_failed(ssrs_migration):
    ssrs_migration.start()
    ssrs_migration.fail()
    assert ssrs_migration.status == UpliftStatus.FAILED


def test_migration_validate_sets_validated(ssrs_migration):
    ssrs_migration.start()
    ssrs_migration.complete()
    ssrs_migration.validate(performance_improvement_pct=65.0)
    assert ssrs_migration.status == UpliftStatus.VALIDATED
    assert ssrs_migration.performance_improvement_pct == pytest.approx(65.0)


# ---------------------------------------------------------------------------
# ReportMigration — properties
# ---------------------------------------------------------------------------


def test_migration_is_complete_after_migrated(ssrs_migration):
    ssrs_migration.start()
    ssrs_migration.complete()
    assert ssrs_migration.is_complete is True


def test_migration_is_complete_after_validated(ssrs_migration):
    ssrs_migration.start()
    ssrs_migration.complete()
    ssrs_migration.validate()
    assert ssrs_migration.is_complete is True


def test_migration_is_not_complete_when_pending(ssrs_migration):
    assert ssrs_migration.is_complete is False


def test_migration_is_validated(ssrs_migration):
    ssrs_migration.start()
    ssrs_migration.complete()
    ssrs_migration.validate()
    assert ssrs_migration.is_validated is True


def test_migration_is_failed(ssrs_migration):
    ssrs_migration.start()
    ssrs_migration.fail()
    assert ssrs_migration.is_failed is True


def test_migration_performance_improved_true(ssrs_migration):
    ssrs_migration.validate(performance_improvement_pct=30.0)
    assert ssrs_migration.performance_improved is True


def test_migration_performance_improved_false_when_none(ssrs_migration):
    assert ssrs_migration.performance_improved is False


def test_migration_performance_improved_false_when_negative(ssrs_migration):
    ssrs_migration.validate(performance_improvement_pct=-5.0)
    assert ssrs_migration.performance_improved is False


def test_migration_is_ssrs_source(ssrs_migration):
    assert ssrs_migration.is_ssrs_source is True


def test_migration_is_tableau_source(tableau_migration):
    assert tableau_migration.is_tableau_source is True


def test_migration_is_databricks_sql_target(ssrs_migration):
    assert ssrs_migration.is_databricks_sql_target is True


def test_migration_needs_optimization_from_complex_dataset(tableau_migration):
    assert tableau_migration.needs_optimization is True


def test_migration_does_not_need_optimization(ssrs_migration):
    assert ssrs_migration.needs_optimization is False


# ---------------------------------------------------------------------------
# UpliftProgramme
# ---------------------------------------------------------------------------


@pytest.fixture
def programme(ssrs_migration, tableau_migration, simple_dataset):
    prog = UpliftProgramme(programme_id="prog_2024_q1")
    prog.add_migration(ssrs_migration)
    prog.add_migration(tableau_migration)
    # Add a third SSRS migration
    r3 = ReportMigration(
        "r003", "Weekly KPI", ReportSourceType.SSRS,
        ReportTargetPlatform.DBT_MODEL, simple_dataset
    )
    prog.add_migration(r3)
    return prog


def test_programme_add_migration(programme):
    assert len(programme.migrations) == 3


def test_programme_add_duplicate_raises(programme, simple_dataset):
    with pytest.raises(ValueError, match="Duplicate report_id"):
        programme.add_migration(
            ReportMigration("r001", "dup", ReportSourceType.SSRS,
                            ReportTargetPlatform.DATABRICKS_SQL, simple_dataset)
        )


def test_programme_get_migration(programme):
    m = programme.get_migration("r002")
    assert m is not None
    assert m.report_name == "Executive Dashboard"


def test_programme_get_migration_missing_returns_none(programme):
    assert programme.get_migration("nonexistent") is None


def test_programme_get_by_source_ssrs(programme):
    ssrs = programme.get_by_source(ReportSourceType.SSRS)
    assert len(ssrs) == 2


def test_programme_get_by_source_tableau(programme):
    tableau = programme.get_by_source(ReportSourceType.TABLEAU)
    assert len(tableau) == 1


def test_programme_get_validated(programme):
    m = programme.get_migration("r001")
    m.start()
    m.complete()
    m.validate(performance_improvement_pct=50.0)
    assert len(programme.get_validated()) == 1


def test_programme_get_failed(programme):
    programme.get_migration("r002").fail()
    assert len(programme.get_failed()) == 1


def test_programme_get_needing_optimization(programme):
    # only r002 (complex_dataset) requires optimization
    needs = programme.get_needing_optimization()
    assert len(needs) == 1
    assert needs[0].report_id == "r002"


def test_programme_ssrs_count(programme):
    assert programme.ssrs_count == 2


def test_programme_tableau_count(programme):
    assert programme.tableau_count == 1


def test_programme_completion_rate_all_complete(programme):
    for m in programme.migrations:
        m.start()
        m.complete()
    assert programme.completion_rate == pytest.approx(1.0)


def test_programme_completion_rate_zero_when_no_complete(programme):
    assert programme.completion_rate == 0.0


def test_programme_overall_performance_improvement(programme):
    m = programme.get_migration("r001")
    m.start()
    m.complete()
    m.validate(performance_improvement_pct=60.0)
    result = programme.overall_performance_improvement
    assert result == pytest.approx(60.0)


def test_programme_overall_performance_improvement_none_when_no_validated(programme):
    assert programme.overall_performance_improvement is None


def test_programme_summary_keys(programme):
    s = programme.summary
    assert s["total_migrations"] == 3
    assert s["ssrs_migrations"] == 2
    assert s["tableau_migrations"] == 1
    assert "overall_performance_improvement" in s
