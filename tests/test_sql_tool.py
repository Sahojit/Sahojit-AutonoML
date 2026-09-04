"""
Unit tests for SQLQueryTool — read-only guard and injection protection.
"""
import pytest

from tools.sql_tool import SQLQueryTool


@pytest.fixture
def tool():
    t = SQLQueryTool(database_url="sqlite:///:memory:", read_only=True)
    with t._engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE t (id INTEGER, name TEXT)")
        conn.exec_driver_sql("INSERT INTO t (id, name) VALUES (1, 'a'), (2, 'b')")
    return t


@pytest.fixture
def writable_tool():
    t = SQLQueryTool(database_url="sqlite:///:memory:", read_only=False)
    with t._engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE t (id INTEGER, name TEXT)")
    return t


class TestReadOnlyGuard:
    def test_select_allowed(self, tool):
        result = tool.execute("SELECT * FROM t")
        assert result["success"] is True

    def test_insert_blocked(self, tool):
        result = tool.execute("INSERT INTO t (id, name) VALUES (3, 'c')")
        assert result["success"] is False
        assert "not permitted" in result["error"]

    def test_drop_blocked(self, tool):
        result = tool.execute("DROP TABLE t")
        assert result["success"] is False

    def test_update_blocked(self, tool):
        result = tool.execute("UPDATE t SET name='x'")
        assert result["success"] is False


class TestMultiStatementInjectionGuard:
    def test_select_then_drop_blocked(self, tool):
        result = tool.execute("SELECT * FROM t; DROP TABLE t;")
        assert result["success"] is False
        assert "Multiple SQL statements" in result["error"]

    def test_select_then_drop_blocked_no_trailing_semicolon(self, tool):
        result = tool.execute("SELECT * FROM t; DROP TABLE t")
        assert result["success"] is False
        assert "Multiple SQL statements" in result["error"]

    def test_single_trailing_semicolon_allowed(self, tool):
        result = tool.execute("SELECT * FROM t;")
        assert result["success"] is True

    def test_plain_select_allowed(self, tool):
        result = tool.execute("SELECT * FROM t")
        assert result["success"] is True

    def test_stacked_query_blocked_even_in_write_mode(self, writable_tool):
        """Multi-statement guard applies regardless of read_only mode."""
        result = writable_tool.execute("SELECT * FROM t; DROP TABLE t;")
        assert result["success"] is False
        assert "Multiple SQL statements" in result["error"]

    def test_table_survives_injection_attempt(self, tool):
        tool.execute("SELECT * FROM t; DROP TABLE t;")
        # Table must still exist and be queryable
        result = tool.execute("SELECT * FROM t")
        assert result["success"] is True
        assert result["row_count"] == 2
