# sql-server-databricks-migration-poc

Data Engineer POC demonstrating SQL Server to Azure Databricks migration lifecycle for stored procedures, views, and functions — plus SSRS/Tableau reporting uplift tracking to Databricks SQL and dbt — built for large-scale T-SQL reengineering and legacy BI modernisation programmes.

## What This Demonstrates

### SQL Server Object Migration (`migration/stored_proc_migrator.py`)
- **T-SQL object classification**: STORED_PROCEDURE, VIEW, FUNCTION, TRIGGER, TABLE type modelling
- **Migration complexity scoring**: LOW/MEDIUM/HIGH/CRITICAL tier system with complexity_score property
- **Migration lifecycle state machine**: PENDING → IN_PROGRESS → MIGRATED → VALIDATED / FAILED
- **Target platform routing**: DATABRICKS_SQL, DBT_MODEL, PYSPARK, DELTA_LIVE_TABLES
- **Accuracy validation**: post-migration dataset accuracy_pct with configurable threshold checking
- **Batch execution ordering**: topological grouping by complexity tier (LOW migrated before HIGH)
- **Migration summary metrics**: validation rate, average accuracy, high-complexity count, dbt target count

### SSRS & Tableau Reporting Uplift (`reporting/ssrs_uplift_tracker.py`)
- **Legacy report source classification**: SSRS, TABLEAU, POWER_BI, CRYSTAL_REPORTS
- **Uplift target routing**: DATABRICKS_SQL, DBT_MODEL, POWER_BI_EMBEDDED, TABLEAU_CLOUD
- **Dataset complexity assessment**: query complexity (LOW/MEDIUM/HIGH), large dataset detection, stored proc dependency flagging
- **Performance improvement tracking**: pre/post migration query time improvement percentage
- **Optimisation flagging**: `requires_optimization` for complex queries and stored-proc-backed reports
- **Programme-level reporting**: completion rate, overall performance improvement, SSRS/Tableau counts

## Project Structure

```
sql-server-databricks-migration-poc/
├── migration/
│   └── stored_proc_migrator.py   # T-SQL object migration lifecycle + batch ordering
├── reporting/
│   └── ssrs_uplift_tracker.py    # SSRS/Tableau reporting uplift tracking
├── tests/
│   ├── conftest.py               # sys.path bootstrap
│   ├── test_stored_proc_migrator.py   # 48 tests
│   └── test_ssrs_uplift_tracker.py    # 35 tests
└── README.md
```

## Running Tests

```bash
pip install pytest
pytest tests/ -v
# 83 passed
```

## Key Design Patterns

- **Complexity-ordered batch execution**: `get_execution_order()` groups tasks by complexity tier so low-risk objects migrate first, validating the migration pattern before high-complexity objects
- **Accuracy threshold gates**: `accuracy_above_threshold(threshold=99.0)` enforces configurable accuracy requirements on post-migration validation runs
- **Optimisation flagging**: `requires_optimization` combines query complexity and stored proc usage to identify reports needing Databricks SQL query reengineering
- **Performance baseline tracking**: `avg_query_seconds` on datasets enables pre/post improvement measurement for SSRS → Databricks uplift justification
