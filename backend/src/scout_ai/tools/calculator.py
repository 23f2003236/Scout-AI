"""Safe AST-based mathematical calculator tool.

Beginner note:
    Never pass LLM-generated math strings to Python's built-in `eval()`!
    An attacker (or prompt injection) could trick the LLM into evaluating
    `__import__('os').system(...)`. Instead, we parse the expression into an
    Abstract Syntax Tree (`ast`) and ONLY allow arithmetic operators and a small
    whitelist of math functions.
"""

from __future__ import annotations

import ast
import math
import operator
from typing import Any

from langchain_core.tools import tool

# Allowed binary arithmetic operators
_BINARY_OPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

# Allowed unary operators (e.g., -5 or +3)
_UNARY_OPS: dict[type[ast.unaryop], Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

# Whitelisted mathematical functions and constants
_SAFE_FUNCS: dict[str, Any] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "ceil": math.ceil,
    "floor": math.floor,
}

_SAFE_CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
}

MAX_EXPONENT = 1000


def safe_evaluate_math(expression: str) -> float | int:
    """Safely evaluate a mathematical expression string using Python's AST."""
    cleaned = expression.strip().replace("^", "**")
    if not cleaned or len(cleaned) > 300:
        raise ValueError("Expression must be between 1 and 300 characters.")

    tree = ast.parse(cleaned, mode="eval")
    return _eval_node(tree.body)


def _eval_node(node: ast.AST) -> float | int:
    """Recursively evaluate an AST node against the strict whitelist."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value

    if isinstance(node, ast.Name) and node.id in _SAFE_CONSTANTS:
        return _SAFE_CONSTANTS[node.id]

    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand))

    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        # Guard against denial-of-service exponents like `9 ** 9 ** 9`
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_EXPONENT:
            raise ValueError(f"Exponent {right} exceeds safety limit ({MAX_EXPONENT}).")
        return _BINARY_OPS[type(node.op)](left, right)

    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        func_name = node.func.id
        if func_name in _SAFE_FUNCS and not node.keywords:
            args = [_eval_node(arg) for arg in node.args]
            return _SAFE_FUNCS[func_name](*args)

    raise ValueError(f"Unsupported or unsafe expression element: {ast.dump(node)}")


@tool
def calculator(expression: str) -> str:
    """Evaluate a mathematical expression safely (e.g., '(19.99 * 12) + 45' or 'sqrt(144)')."""
    try:
        result = safe_evaluate_math(expression)
        # Format clean integers without trailing `.0` when exact
        if isinstance(result, float) and result.is_integer():
            return f"{expression} = {int(result)}"
        if isinstance(result, float):
            return f"{expression} = {round(result, 6)}"
        return f"{expression} = {result}"
    except Exception as exc:
        return f"Calculation error for '{expression}': {exc}"
