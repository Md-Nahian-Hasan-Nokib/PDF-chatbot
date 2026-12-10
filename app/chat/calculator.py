"""Step 5a: do the arithmetic in Python, never in the LLM.

The LLM only writes the expression, for example "40 + 2.1*70 - 1.5*5".
We parse it and allow numbers, + - * / **, brackets, a few maths functions and the
names of earlier results. Nothing else can run, so this is not eval().
"""
import ast
import math
import operator
import re

OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}
FUNCTIONS = {
    "exp": math.exp,
    "sqrt": math.sqrt,
    "log": math.log,
    "ln": math.log,
    "log2": math.log2,
    "abs": abs,
    "min": min,
    "max": max,
    "round": round,
}
CONSTANTS = {"e": math.e, "pi": math.pi}


class CalculationError(Exception):
    pass


def calculate(expression, names=None):
    """Value of one arithmetic expression."""
    names = {**CONSTANTS, **(names or {})}
    text = expression.replace("−", "-").replace("–", "-").replace("×", "*").replace("÷", "/").replace("^", "**")
    if len(text) > 300:
        raise CalculationError("Expression is too long")

    def value(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            left, right = value(node.left), value(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 100:
                raise CalculationError("Exponent is too large")
            return OPERATORS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
            return OPERATORS[type(node.op)](value(node.operand))
        if isinstance(node, ast.Name) and node.id in names:
            return names[node.id]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS and not node.keywords:
            return FUNCTIONS[node.func.id](*[value(a) for a in node.args])
        raise CalculationError(f"Not allowed in a calculation: {ast.unparse(node)}")

    try:
        return float(value(ast.parse(text.strip(), mode="eval").body))
    except CalculationError:
        raise
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, TypeError) as error:
        raise CalculationError(f"Cannot calculate '{expression}': {error}") from error


def run_steps(steps):
    """Run named steps in order. A later step may use the name of an earlier one."""
    results, names = [], {}
    for step in steps:
        name = re.sub(r"\W+", "_", str(step.get("name", "result"))).strip("_").lower() or "result"
        expression = str(step.get("expression", ""))
        names[name] = calculate(expression, names)
        results.append({"name": name, "expression": expression, "value": names[name]})
    return results


def pretty(number):
    """179.5 -> '179.5', 0.316666 -> '0.3167', 1200000.0 -> '1,200,000'."""
    if number == 0 or abs(number) >= 1e-3:
        text = f"{number:,.4f}".rstrip("0").rstrip(".")
        return text if text not in ("-0", "") else "0"
    return f"{number:.3g}"
