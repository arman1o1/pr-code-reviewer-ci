"""Python AST syntax and security analysis tools for pr-code-reviewer-ci."""

import ast
from typing import Any, Dict, List
from langchain.tools import tool


class CodeQualityVisitor(ast.NodeVisitor):
    """AST visitor detecting common Python logic flaws, security vulnerabilities, and antipatterns."""

    def __init__(self):
        self.findings: List[Dict[str, Any]] = []
        self.tainted_sql_vars: set = set()
        self.context_managed_calls: set = set()

    def visit_With(self, node: ast.With):
        # Record context expressions to avoid false positives on with open(...)
        for item in node.items:
            if isinstance(item.context_expr, ast.Call):
                self.context_managed_calls.add(item.context_expr)
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign):
        # Detect string-interpolated SQL statements assigned to variables
        is_dynamic_str = isinstance(node.value, (ast.JoinedStr, ast.BinOp))
        sql_keywords = ("select", "insert", "update", "delete", "where", "from")
        raw_dump = ast.dump(node.value).lower()
        if is_dynamic_str and any(kw in raw_dump for kw in sql_keywords):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self.tainted_sql_vars.add(target.id)
                    self.findings.append({
                        "type": "security_flaw",
                        "line": node.lineno,
                        "issue": f"SQL query built using direct string interpolation/concatenation in variable '{target.id}'.",
                        "impact": "High-severity SQL Injection vulnerability allowing data exfiltration or tampering."
                    })
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        # 1. Detect eval / exec
        if isinstance(node.func, ast.Name):
            if node.func.id in ("eval", "exec"):
                self.findings.append({
                    "type": "security_flaw",
                    "line": node.lineno,
                    "issue": f"Dangerous dynamic execution via '{node.func.id}()'.",
                    "impact": "Remote code execution if input contains untrusted data."
                })
        
        # 2. Detect unparameterized SQL queries in cursor.execute(...)
        if isinstance(node.func, ast.Attribute) and node.func.attr in ("execute", "executemany"):
            if node.args:
                first_arg = node.args[0]
                is_direct_interpolated = isinstance(first_arg, (ast.JoinedStr, ast.BinOp))
                is_tainted_var = isinstance(first_arg, ast.Name) and first_arg.id in self.tainted_sql_vars
                if is_direct_interpolated:
                    self.findings.append({
                        "type": "security_flaw",
                        "line": node.lineno,
                        "issue": "SQL query built using direct string interpolation/concatenation.",
                        "impact": "High-severity SQL Injection vulnerability allowing data exfiltration or tampering."
                    })
                elif is_tainted_var and not any(f.get("line") == node.lineno for f in self.findings):
                    self.findings.append({
                        "type": "security_flaw",
                        "line": node.lineno,
                        "issue": f"Unparameterized SQL query execution using tainted variable '{first_arg.id}'.",
                        "impact": "High-severity SQL Injection vulnerability allowing data exfiltration or tampering."
                    })

        # 3. Detect unclosed files (open() called without 'with' statement)
        if isinstance(node.func, ast.Name) and node.func.id == "open":
            if node not in self.context_managed_calls:
                self.findings.append({
                    "type": "edge_case",
                    "line": node.lineno,
                    "issue": "Direct call to 'open()' without 'with' context manager.",
                    "impact": "Potential file descriptor leak under high concurrency or unhandled exceptions."
                })

        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef):
        # 4. Detect mutable default arguments (e.g., def fn(items=[]))
        all_defaults = list(node.args.defaults) + [d for d in node.args.kw_defaults if d is not None]
        for default in all_defaults:
            if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                repr_str = ast.unparse(default) if hasattr(ast, "unparse") else ast.dump(default)
                self.findings.append({
                    "type": "logic_error",
                    "line": default.lineno,
                    "issue": f"Mutable default argument '{repr_str}' in function '{node.name}'.",
                    "impact": "Shared state mutation across repeated function calls causing unexpected side-effects."
                })
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler):
        # 5. Detect bare except: or silent pass in except block
        if node.type is None:
            self.findings.append({
                "type": "logic_error",
                "line": node.lineno,
                "issue": "Bare 'except:' catching all exceptions including SystemExit and KeyboardInterrupt.",
                "impact": "Masks critical runtime failures and complicates troubleshooting."
            })
        elif len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
            self.findings.append({
                "type": "logic_error",
                "line": node.lineno,
                "issue": "Silent exception suppression ('except: pass').",
                "impact": "Production errors will fail silently, leading to corrupted downstream application state."
            })
        self.generic_visit(node)


@tool
def inspect_python_ast(code: str) -> str:
    """Analyze Python code syntax and detect AST-level security vulnerabilities and logic defects."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return f"SYNTAX ERROR at line {e.lineno}: {e.msg}\nInvalid Python syntax prevents AST analysis."

    visitor = CodeQualityVisitor()
    visitor.visit(tree)

    if not visitor.findings:
        return "✓ AST Analysis Passed: No immediate AST-level security flaws or dangerous antipatterns detected."

    lines = [f"Found {len(visitor.findings)} potential issue(s) via AST inspection:"]
    for idx, f in enumerate(visitor.findings, 1):
        lines.append(
            f"{idx}. [{f['type'].upper()}] Line {f['line']}: {f['issue']}\n   Impact: {f['impact']}"
        )
    return "\n".join(lines)
