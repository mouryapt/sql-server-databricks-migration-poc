"""
SSRS and Tableau reporting uplift tracker for cloud migration to Databricks SQL.

Demonstrates: report migration lifecycle (SSRS/Tableau → Databricks SQL/dbt),
dataset complexity classification, performance improvement tracking, validation
accuracy measurement, and uplift programme summary reporting.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


class ReportSourceType(Enum):
    SSRS = "ssrs"
    TABLEAU = "tableau"
    POWER_BI = "power_bi"
    CRYSTAL_REPORTS = "crystal_reports"


class ReportTargetPlatform(Enum):
    DATABRICKS_SQL = "databricks_sql"
    DBT_MODEL = "dbt_model"
    POWER_BI_EMBEDDED = "power_bi_embedded"
    TABLEAU_CLOUD = "tableau_cloud"


class QueryComplexity(Enum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3


class UpliftStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    MIGRATED = "migrated"
    VALIDATED = "validated"
    FAILED = "failed"


@dataclass
class ReportDataset:
    """Dataset backing a legacy report, with complexity and performance metadata."""

    dataset_id: str
    source_query_complexity: QueryComplexity
    row_count: int
    uses_stored_proc: bool = False
    avg_query_seconds: Optional[float] = None  # baseline query time

    @property
    def is_complex_query(self) -> bool:
        return self.source_query_complexity == QueryComplexity.HIGH

    @property
    def requires_optimization(self) -> bool:
        """Flag datasets that need query reengineering on Databricks."""
        return self.is_complex_query or self.uses_stored_proc

    @property
    def is_large_dataset(self) -> bool:
        return self.row_count >= 1_000_000

    @property
    def has_baseline_timing(self) -> bool:
        return self.avg_query_seconds is not None


@dataclass
class ReportMigration:
    """Tracks the uplift lifecycle of a single report from legacy BI to Databricks."""

    report_id: str
    report_name: str
    source_type: ReportSourceType
    target_platform: ReportTargetPlatform
    dataset: ReportDataset
    status: UpliftStatus = UpliftStatus.PENDING
    performance_improvement_pct: Optional[float] = None  # positive = faster

    def start(self) -> None:
        self.status = UpliftStatus.IN_PROGRESS

    def complete(self, performance_improvement_pct: Optional[float] = None) -> None:
        self.status = UpliftStatus.MIGRATED
        if performance_improvement_pct is not None:
            self.performance_improvement_pct = performance_improvement_pct

    def fail(self) -> None:
        self.status = UpliftStatus.FAILED

    def validate(self, performance_improvement_pct: Optional[float] = None) -> None:
        self.status = UpliftStatus.VALIDATED
        if performance_improvement_pct is not None:
            self.performance_improvement_pct = performance_improvement_pct

    @property
    def is_complete(self) -> bool:
        return self.status in (UpliftStatus.MIGRATED, UpliftStatus.VALIDATED)

    @property
    def is_validated(self) -> bool:
        return self.status == UpliftStatus.VALIDATED

    @property
    def is_failed(self) -> bool:
        return self.status == UpliftStatus.FAILED

    @property
    def performance_improved(self) -> bool:
        """True if the migrated report runs faster than the legacy source."""
        if self.performance_improvement_pct is None:
            return False
        return self.performance_improvement_pct > 0

    @property
    def is_ssrs_source(self) -> bool:
        return self.source_type == ReportSourceType.SSRS

    @property
    def is_tableau_source(self) -> bool:
        return self.source_type == ReportSourceType.TABLEAU

    @property
    def is_databricks_sql_target(self) -> bool:
        return self.target_platform == ReportTargetPlatform.DATABRICKS_SQL

    @property
    def needs_optimization(self) -> bool:
        return self.dataset.requires_optimization


@dataclass
class UpliftProgramme:
    """Programme tracking all report migrations from legacy BI to Databricks."""

    programme_id: str
    migrations: List[ReportMigration] = field(default_factory=list)

    def add_migration(self, migration: ReportMigration) -> None:
        if any(m.report_id == migration.report_id for m in self.migrations):
            raise ValueError(f"Duplicate report_id: {migration.report_id}")
        self.migrations.append(migration)

    def get_migration(self, report_id: str) -> Optional[ReportMigration]:
        return next((m for m in self.migrations if m.report_id == report_id), None)

    def get_by_source(self, source_type: ReportSourceType) -> List[ReportMigration]:
        return [m for m in self.migrations if m.source_type == source_type]

    def get_validated(self) -> List[ReportMigration]:
        return [m for m in self.migrations if m.is_validated]

    def get_failed(self) -> List[ReportMigration]:
        return [m for m in self.migrations if m.is_failed]

    def get_needing_optimization(self) -> List[ReportMigration]:
        return [m for m in self.migrations if m.needs_optimization]

    @property
    def overall_performance_improvement(self) -> Optional[float]:
        """Average performance improvement across all improved validated reports."""
        improved = [
            m for m in self.migrations
            if m.is_validated and m.performance_improvement_pct is not None
        ]
        if not improved:
            return None
        return sum(m.performance_improvement_pct for m in improved) / len(improved)

    @property
    def ssrs_count(self) -> int:
        return len(self.get_by_source(ReportSourceType.SSRS))

    @property
    def tableau_count(self) -> int:
        return len(self.get_by_source(ReportSourceType.TABLEAU))

    @property
    def completion_rate(self) -> float:
        if not self.migrations:
            return 0.0
        complete = [m for m in self.migrations if m.is_complete]
        return len(complete) / len(self.migrations)

    @property
    def summary(self) -> Dict:
        return {
            "programme_id": self.programme_id,
            "total_migrations": len(self.migrations),
            "validated": len(self.get_validated()),
            "failed": len(self.get_failed()),
            "ssrs_migrations": self.ssrs_count,
            "tableau_migrations": self.tableau_count,
            "completion_rate": self.completion_rate,
            "overall_performance_improvement": self.overall_performance_improvement,
        }
