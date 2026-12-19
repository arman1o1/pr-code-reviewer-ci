"""Unit tests for Loop 1 static tools (diff parsing, AST inspection, symbol resolution)."""

from __future__ import annotations

from pathlib import Path

import pytest

from pr_code_reviewer.automation.simulated_runner import load_fixture_diff
from pr_code_reviewer.tools import (
    analyze_python_ast,
    get_changed_files,
    get_file_hunks,
    inspect_python_ast,
    parse_unified_diff,
    resolve_symbol_in_codebase,
)


def test_parse_unified_diff_on_fixture() -> None:
    diff_text = load_fixture_diff("01_sql_injection.diff")
    parsed = parse_unified_diff(diff_text)
    assert len(parsed) == 1
    file_info = parsed[0]
    assert file_info.file_path == "services/user_service.py"
    assert file_info.added_lines == 3
    assert file_info.deleted_lines == 2
    assert not file_info.is_new_file
    assert not file_info.is_deleted_file
    assert len(file_info.hunks) == 1


def test_parse_unified_diff_detects_new_and_deleted_files() -> None:
    diff_text = """\
diff --git a/new_mod.py b/new_mod.py
new file mode 100644
--- /dev/null
+++ b/new_mod.py
@@ -0,0 +1,2 @@
+def hello():
+    return "hi"
diff --git a/old_mod.py b/old_mod.py
deleted file mode 100644
--- a/old_mod.py
+++ /dev/null
@@ -1,2 +0,0 @@
-def bye():
-    return "bye"
"""
    parsed = parse_unified_diff(diff_text)
    assert len(parsed) == 2
    assert parsed[0].is_new_file is True
    assert parsed[0].is_deleted_file is False
    assert parsed[1].is_new_file is False
    assert parsed[1].is_deleted_file is True

    summary = get_changed_files(diff_text)
    assert "(new)" in summary
    assert "(deleted)" in summary


def test_get_file_hunks_exact_and_basename_match() -> None:
    diff_text = load_fixture_diff("01_sql_injection.diff")
    exact = get_file_hunks(diff_text, "services/user_service.py")
    assert "### Diff for services/user_service.py" in exact
    basename = get_file_hunks(diff_text, "user_service.py")
    assert "### Diff for services/user_service.py" in basename
    missing = get_file_hunks(diff_text, "service.py")
    assert "not found" in missing


def test_ast_inspector_detects_sql_injection() -> None:
    vulnerable_code = """
def find_user(username):
    sql = f"SELECT * FROM users WHERE username = '{username}'"
    return cursor.execute(sql)
"""
    result = inspect_python_ast(vulnerable_code)
    assert "SQL query built using direct string interpolation" in result
    assert "SQL Injection vulnerability" in result


def test_ast_inspector_context_managers_and_async_def() -> None:
    code = """
def leak(path):
    f = open(path, "r")
    return f.read()

def safe(path):
    with open(path, "r") as f:
        return f.read()

async def bad_async(items=[]):
    return items
"""
    findings = analyze_python_ast(code)
    issues = [f["issue"] for f in findings]
    assert any("Direct call to 'open()'" in msg for msg in issues)
    assert sum("Direct call to 'open()'" in msg for msg in issues) == 1
    assert any("Mutable default argument '[]' in function 'bad_async'" in msg for msg in issues)


def test_ast_inspector_eval_bare_except_and_syntax_error() -> None:
    code = """
def run(expr):
    try:
        return eval(expr)
    except:
        pass
"""
    findings = analyze_python_ast(code)
    types = {f["type"] for f in findings}
    assert "security_flaw" in types
    assert "logic_error" in types

    syntax_res = inspect_python_ast("def broken(:\n    pass")
    assert "SYNTAX ERROR" in syntax_res


def test_resolve_symbol_in_codebase_and_boundary_guard(tmp_path: Path) -> None:
    sample = tmp_path / "sample.py"
    sample.write_text("def target_fn():\n    return 1\n\nx = target_fn()\n", encoding="utf-8")

    output = resolve_symbol_in_codebase("target_fn", str(tmp_path), boundary_dir=tmp_path)
    assert "DEFINITION in `sample.py:1`" in output
    assert "USAGE in `sample.py:4`" in output

    with pytest.raises(PermissionError):
        resolve_symbol_in_codebase("target_fn", str(tmp_path.parent), boundary_dir=tmp_path)
