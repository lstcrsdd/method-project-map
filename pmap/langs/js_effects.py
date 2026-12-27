"""Lexical JS/TS hints for shared variables and deferred object methods."""

from __future__ import annotations

from pmap.langs.base import Call, Decl, FileFacts, line_of, text, walk

_MUTATORS = {"add", "clear", "delete", "set", "push", "pop", "shift", "unshift", "splice",
             "sort", "reverse", "fill", "copyWithin"}
_MEMBERS = {"member_expression", "subscript_expression"}
_FUNCTIONS = {"arrow_function", "function_expression", "function_declaration",
              "generator_function", "generator_function_declaration", "method_definition"}


def module_names(root, src: bytes) -> set[str]:
    """Track only simple module bindings. A write must also be seen before use."""
    names = set()
    for stmt in root.named_children:
        if stmt.type == "export_statement":
            stmt = stmt.child_by_field_name("declaration")
        if stmt is None or stmt.type not in ("lexical_declaration", "variable_declaration"):
            continue
        for item in stmt.named_children:
            if item.type != "variable_declarator":
                continue
            name, value = item.child_by_field_name("name"), item.child_by_field_name("value")
            if name is None or name.type != "identifier" or (value and value.type in _FUNCTIONS):
                continue
            if stmt.children[0].type == "const" and (
                not value or value.type not in ("array", "object", "new_expression")
            ):
                continue
            names.add(text(name, src))
    return names


def _access(node, src: bytes) -> str:
    # Follow the receiver only. In table[key] = v, key is a read.
    while node.parent.type in _MEMBERS and node.parent.child_by_field_name("object") == node:
        node = node.parent
    parent = node.parent
    if parent.type in ("assignment_expression", "augmented_assignment_expression"):
        if parent.child_by_field_name("left") == node:
            return "write" if parent.type == "assignment_expression" else "read_write"
    if parent.type == "update_expression":
        return "read_write"
    if parent.type == "unary_expression" and parent.children[0].type == "delete":
        return "write"
    if node.type == "member_expression" and parent.type == "call_expression" and (
        parent.child_by_field_name("function") == node
    ):
        prop = node.child_by_field_name("property")
        if prop and text(prop, src) in _MUTATORS:
            return "write"
    return "read"


def collect(fn, decl: Decl, src: bytes, facts: FileFacts, names: set[str]) -> None:
    """Keep lexical evidence separate from resolved runtime calls.

    Drop a name throughout this declaration if a nested scope might bind it.
    This deliberately undercounts shadowed closures instead of leaking locals.
    """
    shadowed = set()
    access = {}
    deferred = []
    hooks = []
    stack = [(fn, False)]
    while stack:
        node, in_method = stack.pop()
        kind = node.type
        if kind in ("class_body", "type_annotation", "type_arguments", "type_parameters",
                    "type_alias_declaration", "interface_declaration"):
            continue
        if kind == "method_definition" and node != fn:
            in_method = node.parent.type == "object"
        if kind in _FUNCTIONS or kind in ("variable_declarator", "catch_clause", "class_declaration",
                                         "for_in_statement"):
            for field in ("parameters", "parameter", "name", "left"):
                pattern = node.child_by_field_name(field)
                if pattern:
                    shadowed.update(text(n, src) for n in walk(pattern)
                                    if n.type in ("identifier", "shorthand_property_identifier_pattern"))
        if kind in ("identifier", "shorthand_property_identifier") and names:
            key = text(node, src)
            if key in names:
                mode = _access(node, src)
                access[key] = mode if access.get(key, mode) == mode else "read_write"
        if in_method and kind == "call_expression":
            callee = node.child_by_field_name("function")
            if callee and callee.type == "identifier":
                deferred.append((text(callee, src), line_of(node)))
        if kind == "subscript_expression":
            key = node.child_by_field_name("index")
            parent = node.parent
            if key and key.type == "identifier":
                if parent.type == "call_expression" and parent.child_by_field_name("function") == node:
                    hooks.append((text(key, src), line_of(node), "invoke"))
                elif parent.type == "assignment_expression" and parent.child_by_field_name("left") == node:
                    value = parent.child_by_field_name("right")
                    if value and value.type in _FUNCTIONS:
                        hooks.append((text(key, src), line_of(node), "register"))
        stack.extend((child, in_method) for child in reversed(node.named_children))
    decl.module_state = {k: v for k, v in access.items() if k not in shadowed}
    facts.symbol_hooks.extend((decl, key, line, op) for key, line, op in hooks if key not in shadowed)
    for name, line in deferred:
        if name not in shadowed:
            facts.calls.append(Call(line, decl, [name], deferred=True))
