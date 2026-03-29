"""
SQL Server to Azure Databricks migration framework for stored procedures,
views, and legacy T-SQL object reengineering.

Demonstrates: T-SQL object complexity scoring, migration lifecycle state machine,
topological batch execution ordering by complexity, dataset validation with accuracy
thresholds, and migration programme summary reporting.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


class TsqlObjectType(Enum):
    STORED_PROCEDURE = "stored_procedure"
    VIEW = "view"
    FUNCTION = "function"
    TRIGGER = "trigger"
    TABLE = "table"


class MigrationComplexity(Enum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4


class MigrationStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    MIGRATED = "migrated"
    VALIDATED = "validated"
    FAILED = "failed"


class TargetPlatform(Enum):
    DATABRICKS_SQL = "databricks_sql"
    DBT_MODEL = "dbt_model"
    PYSPARK = "pyspark"
    DELTA_LIVE_TABLES = "delta_live_tables"


@dataclass
class TsqlObject:
    """A SQL Server object (stored proc, view, function) pending migration."""

    object_name: str
    object_type: TsqlObjectType
    line_count: int
    complexity: MigrationComplexity
    dependent_object_names: List[str] = field(default_factory=list)

    @property
    def has_dependencies(self) -> bool:
        return len(self.dependent_object_names) > 0

    @property
    def is_stored_procedure(self) -> bool:
        return self.object_type == TsqlObjectType.STORED_PROCEDURE

    @property
    def is_view(self) -> bool:
        return self.object_type == TsqlObjectType.VIEW

    @property
    def is_function(self) -> bool:
        return self.object_type == TsqlObjectType.FUNCTION

    @property
    def is_high_complexity(self) -> bool:
        return self.complexity in (MigrationComplexity.HIGH, MigrationComplexity.CRITICAL)

    @property
    def complexity_score(self) -> int:
        return self.complexity.value


@dataclass
class MigrationTask:
    """Tracks the migration lifecycle of a single T-SQL object."""

    task_id: str
    tsql_object: TsqlObject
    target_platform: TargetPlatform
    status: MigrationStatus = MigrationStatus.PENDING
    rows_validated: int = 0
    accuracy_pct: Optional[float] = None  # 0.0–100.0

    def start(self) -> None:
        self.status = MigrationStatus.IN_PROGRESS

    def complete(self, rows_validated: int = 0) -> None:
        self.status = MigrationStatus.MIGRATED
        self.rows_validated = rows_validated

    def fail(self) -> None:
        self.status = MigrationStatus.FAILED

    def validate(self, accuracy_pct: float) -> None:
        """Record post-migration accuracy check result."""
        self.accuracy_pct = accuracy_pct
        self.status = MigrationStatus.VALIDATED

    @property
    def is_complete(self) -> bool:
        return self.status in (MigrationStatus.MIGRATED, MigrationStatus.VALIDATED)

    @property
    def is_validated(self) -> bool:
        return self.status == MigrationStatus.VALIDATED

    @property
    def is_failed(self) -> bool:
        return self.status == MigrationStatus.FAILED

    def accuracy_above_threshold(self, threshold: float = 99.0) -> bool:
        """Return True if accuracy meets the required threshold."""
        if self.accuracy_pct is None:
            return False
        return self.accuracy_pct >= threshold

    @property
    def is_dbt_target(self) -> bool:
        return self.target_platform == TargetPlatform.DBT_MODEL

    @property
    def is_databricks_sql_target(self) -> bool:
        return self.target_platform == TargetPlatform.DATABRICKS_SQL


@dataclass
class MigrationBatch:
    """A batch of SQL Server objects being migrated to Databricks in priority order."""

    batch_id: str
    tasks: List[MigrationTask] = field(default_factory=list)

    def add_task(self, task: MigrationTask) -> None:
        if any(t.task_id == task.task_id for t in self.tasks):
            raise ValueError(f"Duplicate task_id: {task.task_id}")
        self.tasks.append(task)

    def get_task(self, task_id: str) -> Optional[MigrationTask]:
        return next((t for t in self.tasks if t.task_id == task_id), None)

    def get_execution_order(self) -> List[List[MigrationTask]]:
        """Group tasks by complexity tier (LOW → MEDIUM → HIGH → CRITICAL)."""
        tiers: Dict[int, List[MigrationTask]] = {}
        for task in self.tasks:
            score = task.tsql_object.complexity_score
            tiers.setdefault(score, []).append(task)
        return [tiers[key] for key in sorted(tiers)]

    def get_tasks_by_status(self, status: MigrationStatus) -> List[MigrationTask]:
        return [t for t in self.tasks if t.status == status]

    def get_validated_tasks(self) -> List[MigrationTask]:
        return self.get_tasks_by_status(MigrationStatus.VALIDATED)

    def get_failed_tasks(self) -> List[MigrationTask]:
        return self.get_tasks_by_status(MigrationStatus.FAILED)

    def get_dbt_targets(self) -> List[MigrationTask]:
        return [t for t in self.tasks if t.is_dbt_target]

    @property
    def validation_rate(self) -> float:
        complete = [t for t in self.tasks if t.is_complete]
        if not complete:
            return 0.0
        validated = [t for t in complete if t.is_validated]
        return len(validated) / len(complete)

    @property
    def average_accuracy(self) -> Optional[float]:
        validated = [t for t in self.tasks if t.accuracy_pct is not None]
        if not validated:
            return None
        return sum(t.accuracy_pct for t in validated) / len(validated)

    @property
    def high_complexity_count(self) -> int:
        return sum(1 for t in self.tasks if t.tsql_object.is_high_complexity)

    @property
    def summary(self) -> Dict:
        return {
            "batch_id": self.batch_id,
            "total_tasks": len(self.tasks),
            "validated": len(self.get_validated_tasks()),
            "failed": len(self.get_failed_tasks()),
            "dbt_targets": len(self.get_dbt_targets()),
            "high_complexity": self.high_complexity_count,
            "validation_rate": self.validation_rate,
            "average_accuracy": self.average_accuracy,
        }
