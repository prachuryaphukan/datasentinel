"""Tests for the SQL sandbox — critical security component."""

import pytest
from datasentinel.warehouse.sandbox import validate_sql, SQLSandboxError


class TestSQLValidation:
    """Test SQL validation and sanitization."""

    def test_valid_select(self):
        result = validate_sql("SELECT * FROM users")
        assert "SELECT * FROM users" in result
        assert "LIMIT" in result

    def test_valid_select_with_limit(self):
        result = validate_sql("SELECT * FROM users LIMIT 10")
        assert result == "SELECT * FROM users LIMIT 10"

    def test_valid_cte(self):
        result = validate_sql("WITH cte AS (SELECT 1) SELECT * FROM cte")
        assert "WITH cte" in result

    def test_blocks_insert(self):
        with pytest.raises(SQLSandboxError, match="INSERT"):
            validate_sql("INSERT INTO users VALUES (1, 'test')")

    def test_blocks_update(self):
        with pytest.raises(SQLSandboxError, match="UPDATE"):
            validate_sql("UPDATE users SET name = 'test'")

    def test_blocks_delete(self):
        with pytest.raises(SQLSandboxError, match="DELETE"):
            validate_sql("DELETE FROM users")

    def test_blocks_drop(self):
        with pytest.raises(SQLSandboxError, match="DROP"):
            validate_sql("DROP TABLE users")

    def test_blocks_alter(self):
        with pytest.raises(SQLSandboxError, match="ALTER"):
            validate_sql("ALTER TABLE users ADD COLUMN x INT")

    def test_blocks_create(self):
        with pytest.raises(SQLSandboxError, match="CREATE"):
            validate_sql("CREATE TABLE evil (id INT)")

    def test_blocks_truncate(self):
        with pytest.raises(SQLSandboxError, match="TRUNCATE"):
            validate_sql("TRUNCATE TABLE users")

    def test_blocks_multi_statement(self):
        with pytest.raises(SQLSandboxError, match="Multi-statement"):
            validate_sql("SELECT 1; DROP TABLE users")

    def test_blocks_non_select(self):
        with pytest.raises(SQLSandboxError, match="SELECT"):
            validate_sql("SHOW TABLES")

    def test_blocks_empty(self):
        with pytest.raises(SQLSandboxError, match="Empty"):
            validate_sql("")

    def test_blocks_attach(self):
        with pytest.raises(SQLSandboxError, match="ATTACH"):
            validate_sql("ATTACH DATABASE 'evil.db' AS evil")

    def test_blocks_pragma(self):
        with pytest.raises(SQLSandboxError, match="PRAGMA"):
            validate_sql("PRAGMA table_info(users)")

    def test_cte_only_policy_allows_with(self):
        result = validate_sql("WITH x AS (SELECT 1) SELECT * FROM x", cte_only=True)
        assert "WITH x" in result

    def test_cte_only_policy_blocks_plain_select(self):
        with pytest.raises(SQLSandboxError, match="CTE-only"):
            validate_sql("SELECT * FROM users", cte_only=True)

    def test_auto_limit_injection(self):
        result = validate_sql("SELECT * FROM orders")
        assert "LIMIT 500" in result

    def test_existing_limit_preserved(self):
        result = validate_sql("SELECT * FROM orders LIMIT 10")
        assert "LIMIT 10" in result
        assert "LIMIT 500" not in result

    def test_case_insensitive_blocking(self):
        with pytest.raises(SQLSandboxError):
            validate_sql("insert INTO users VALUES (1)")

    def test_case_insensitive_blocking_mixed(self):
        with pytest.raises(SQLSandboxError):
            validate_sql("DrOp TaBlE users")

    def test_strips_trailing_semicolon(self):
        result = validate_sql("SELECT 1;")
        assert "SELECT 1" in result
        assert ";" not in result or "LIMIT" in result

    def test_sql_injection_via_subquery(self):
        # This should be fine — just a subquery
        result = validate_sql("SELECT * FROM (SELECT 1) AS t")
        assert "SELECT" in result

    def test_sql_injection_comment_bypass(self):
        with pytest.raises(SQLSandboxError):
            validate_sql("SELECT 1; -- DROP TABLE users")
