"""Find JavaScript and TypeScript throw statements with a named source owner."""

from __future__ import annotations

from pathlib import Path

from .base import end_line_of, line_of, parser_for, text
from .javascript import GRAMMAR_BY_EXT, _FUNCTION_VALUES, _walk_same_function


_FUNCTIONS = _FUNCTION_VALUES | {"method_definition", "function_declaration", "generator_function_declaration"}


def _simple_name(node, src):
    if node is not None and node.type == "member_expression":
        node = node.child_by_field_name("property")
    if node is not None and node.type in ("identifier", "property_identifier", "private_property_identifier"):
        return text(node, src)
    return ""


def _owner(fn, src):
    parent = fn.parent
    if fn.type not in _FUNCTION_VALUES:
        return _simple_name(fn.child_by_field_name("name"), src)
    # Use the binding visible to callers, not the inner name of a function expression.
    if parent.type in ("variable_declarator", "field_definition", "public_field_definition"):
        return _simple_name(parent.child_by_field_name("name") or parent.child_by_field_name("property"), src)
    if parent.type == "assignment_expression":
        return _simple_name(parent.child_by_field_name("left"), src)
    if parent.type == "pair":
        return _simple_name(parent.child_by_field_name("key"), src)
    return ""


def _operand(node):
    return next((child for child in node.named_children if child.type != "comment"), None)


def throw_sites(path: str, lines: list[str]):
    """Yield owner, owner line, throw span, error name and operand line. Lines are one-based."""
    grammar = GRAMMAR_BY_EXT.get(Path(path).suffix)
    if not grammar or not any("throw" in line for line in lines):
        return
    try:
        parser = parser_for(grammar)
    except ImportError:
        return
    src = "\n".join(lines).encode("utf-8")
    stack = [parser.parse(src).root_node]
    while stack:
        fn = stack.pop()
        if fn.type not in _FUNCTIONS:
            stack.extend(reversed(fn.named_children))
            continue
        owner = _owner(fn, src)
        if not owner:
            continue
        # The JS map has no declarations for callbacks or functions inside a function.
        for node in _walk_same_function(fn, include_root=False):
            if node.type != "throw_statement" or node.has_error:
                continue
            value = _operand(node)
            if value is None or line_of(value) != line_of(node):  # newline after throw is invalid
                continue
            while value is not None and value.type == "parenthesized_expression":
                value = _operand(value)
            operand_line = line_of(value) if value is not None else line_of(node)
            if value is not None and value.type in ("new_expression", "call_expression"):
                field = "constructor" if value.type == "new_expression" else "function"
                value = value.child_by_field_name(field)
            yield owner, line_of(fn), line_of(node), end_line_of(node), _simple_name(value, src), operand_line
