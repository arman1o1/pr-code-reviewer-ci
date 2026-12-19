"""Python AST syntax and security analysis tools for pr-code-reviewer-ci."""

from __future__ import annotations

import ast
from typing import Any

_SQL_KEYWORDS = ("select", "insert", "update", "delete", "where", "from")


class CodeQualityVisitor(ast.NodeVisitor):
    """AST visitor detecting common Python logic flaws, security vulnerabilities, and antipatterns."""

    def __init__(self) -> None:
        self.findings: list[dict[str, Any]] = []
        self.tainted_sql_vars: set[str] = set()
        self.context_managed_calls: set[ast.Call] = set()

    def _record_context_items(self, items: list[ast.withitem]) -> None:
        for item in items:
            if isinstance(item.context_expr, ast.Call):
                self.context_managed_calls.add(item.context_expr)

    def visit_With(self, node: ast.With) -> None:
        self._record_context_items(node.items)
        self.generic_visit(node)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        self._record_context_items(node.items)
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        is_dynamic_str = isinstance(node.value, (ast.JoinedStr, ast.BinOp))
        raw_dump = ast.dump(node.value).lower()
        if is_dynamic_str and any(kw in raw_dump for kw in _SQL_KEYWORDS):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self.tainted_sql_vars.add(target.id)
                    self.findings.append(
                        {
                            "type": "security_flaw",
                            "line": node.lineno,
                            "issue": (
                                "SQL query built using direct string interpolation/concatenation "
                                f"in variable '{target.id}'."
                            ),
                            "impact": (
                                "High-severity SQL Injection vulnerability allowing data "
                                "exfiltration or tampering."
                            ),
                        }
                    )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        # 1. Detect eval / exec
        if isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
            self.findings.append(
                {
                    "type": "security_flaw",
                    "line": node.lineno,
                    "issue": f"Dangerous dynamic execution via '{node.func.id}()'.",
                    "impact": "Remote code execution if input contains untrusted data.",
                }
            )

        # 2. Detect unparameterized SQL queries in cursor.execute(...)
        if (
            isinstance(node.func, ast.Attribute)
            and node.func.attr in {"execute", "executemany"}
            and node.args
        ):
            first_arg = node.args[0]
            if isinstance(first_arg, (ast.JoinedStr, ast.BinOp)):
                self.findings.append(
                    {
                        "type": "security_flaw",
                        "line": node.lineno,
                        "issue": "SQL query built using direct string interpolation/concatenation.",
                        "impact": (
                            "High-severity SQL Injection vulnerability allowing data "
                            "exfiltration or tampering."
                        ),
                    }
                )
            elif (
                isinstance(first_arg, ast.Name)
                and first_arg.id in self.tainted_sql_vars
                and not any(f.get("line") == node.lineno for f in self.findings)
            ):
                self.findings.append(
                    {
                        "type": "security_flaw",
                        "line": node.lineno,
                        "issue": (
                            "Unparameterized SQL query execution using tainted variable "
                            f"'{first_arg.id}'."
                        ),
                        "impact": (
                            "High-severity SQL Injection vulnerability allowing data "
                            "exfiltration or tampering."
                        ),
                    }
                )

        # 3. Detect unclosed files (open() called without 'with' statement)
        if (
            isinstance(node.func, ast.Name)
            and node.func.id == "open"
            and node not in self.context_managed_calls
        ):
            self.findings.append(
                {
                    "type": "edge_case",
                    "line": node.lineno,
                    "issue": "Direct call to 'open()' without 'with' context manager.",
                    "impact": (
                        "Potential file descriptor leak under high concurrency or unhandled "
                        "exceptions."
                    ),
                }
            )

        self.generic_visit(node)

    def _check_mutable_defaults(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        all_defaults = list(node.args.defaults) + [
            d for d in node.args.kw_defaults if d is not None
        ]
        for default in all_defaults:
            if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                repr_str = ast.unparse(default)
                self.findings.append(
                    {
                        "type": "logic_error",
                        "line": default.lineno,
                        "issue": f"Mutable default argument '{repr_str}' in function '{node.name}'.",
                        "impact": (
                            "Shared state mutation across repeated function calls causing "
                            "unexpected side-effects."
                        ),
                    }
                )

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._check_mutable_defaults(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._check_mutable_defaults(node)
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.type is None:
            self.findings.append(
                {
                    "type": "logic_error",
                    "line": node.lineno,
                    "issue": (
                        "Bare 'except:' catching all exceptions including SystemExit and "
                        "KeyboardInterrupt."
                    ),
                    "impact": "Masks critical runtime failures and complicates troubleshooting.",
                }
            )
        elif len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
            self.findings.append(
                {
                    "type": "logic_error",
                    "line": node.lineno,
                    "issue": "Silent exception suppression ('except: pass').",
                    "impact": (
                        "Production errors will fail silently, leading to corrupted downstream "
                        "application state."
                    ),
                }
            )
        self.generic_visit(node)


def analyze_python_ast(code: str) -> list[dict[str, Any]]:
    """Return structured AST quality findings for Python source code (raises SyntaxError if invalid)."""
    tree = ast.parse(code)
    visitor = CodeQualityVisitor()
    visitor.visit(tree)
    return visitor.findings


def inspect_python_ast(code: str) -> str:
    """Analyze Python code syntax and detect AST-level security vulnerabilities and logic defects."""
    try:
        findings = analyze_python_ast(code)
    except SyntaxError as exc:
        return (
            f"SYNTAX ERROR at line {exc.lineno}: {exc.msg}\n"
            "Invalid Python syntax prevents AST analysis."
        )

    if not findings:
        return (
            "AST Analysis Passed: No immediate AST-level security flaws or dangerous "
            "antipatterns detected."
        )

    lines = [f"Found {len(findings)} potential issue(s) via AST inspection:"]
    for idx, finding in enumerate(findings, 1):
        lines.append(
            f"{idx}. [{finding['type'].upper()}] Line {finding['line']}: {finding['issue']}\n"
            f"   Impact: {finding['impact']}"
        )
    return "\n".join(lines)
