"""
Unit tests for PythonExecutor — isolated subprocess execution, timeout,
resource limits, and working-directory isolation.
"""
import os

import pytest

from tools.python_executor import PythonExecutor


@pytest.fixture
def executor():
    return PythonExecutor(timeout=10, max_memory_mb=2048, max_cpu_seconds=30)


class TestBasicExecution:
    def test_simple_print_succeeds(self, executor):
        result = executor.execute("print('hello')", inject_prelude=False)
        assert result["success"] is True
        assert result["stdout"] == "hello"

    def test_syntax_error_fails(self, executor):
        result = executor.execute("def f(:", inject_prelude=False)
        assert result["success"] is False
        assert result["exit_code"] != 0

    def test_runtime_error_captured_in_stderr(self, executor):
        result = executor.execute("raise ValueError('boom')", inject_prelude=False)
        assert result["success"] is False
        assert "boom" in result["stderr"]

    def test_prelude_injected_gives_access_to_math(self, executor):
        result = executor.execute("print(math.sqrt(4))")
        assert result["success"] is True
        assert result["stdout"] == "2.0"


class TestTimeout:
    def test_infinite_loop_times_out(self):
        ex = PythonExecutor(timeout=1)
        result = ex.execute("while True: pass", inject_prelude=False)
        assert result["success"] is False
        assert "Timeout" in result["stderr"]


class TestWorkingDirectoryIsolation:
    def test_snippet_runs_in_disposable_temp_dir(self, executor):
        result = executor.execute(
            "import os; print(os.getcwd())", inject_prelude=False
        )
        assert result["success"] is True
        assert "pyexec_" in result["stdout"]

    def test_temp_dir_cleaned_up_after_run(self, executor):
        result = executor.execute(
            "import os; print(os.getcwd())", inject_prelude=False
        )
        work_dir = result["stdout"]
        assert not os.path.exists(work_dir)

    def test_files_written_by_snippet_do_not_persist(self, executor):
        executor.execute(
            "open('leftover.txt', 'w').write('x')", inject_prelude=False
        )
        # No leftover.txt should appear in the test's own cwd
        assert not os.path.exists("leftover.txt")


class TestSensitivePatternWarnings:
    def test_os_system_flagged_as_warning(self, executor):
        result = executor.execute("import os\n# os.system('ls')", inject_prelude=False)
        assert "os.system" in result["warnings"]

    def test_clean_code_has_no_warnings(self, executor):
        result = executor.execute("print(1)", inject_prelude=False)
        assert result["warnings"] == []


class TestResourceLimitsDoNotBreakExecution:
    """Resource limits are best-effort; on platforms where they can't be
    lowered (e.g. macOS RLIMIT_AS), execution must still proceed normally
    with no leaked warnings in stdout/stderr."""

    def test_normal_execution_unaffected_by_resource_limits(self, executor):
        result = executor.execute("print(2 + 2)", inject_prelude=False)
        assert result["success"] is True
        assert result["stdout"] == "4"
        assert "resource limit" not in result["stderr"].lower()
