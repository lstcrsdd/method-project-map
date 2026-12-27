"""Read local type declarations and named exports. No project code is executed."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
import re


@dataclass(frozen=True)
class Definition:
    name: str
    owner: str
    first: int
    last: int
    kind: str = "type"
    # Parameter name, annotation, optional/variadic.
    params: tuple = ()


@dataclass
class Surface:
    definitions: list = field(default_factory=list)
    # Public name -> (module, original name). Star exports use "*" twice.
    exports: list = field(default_factory=list)


def _python(text, stub):
    result = Surface()

    def visit(items, owner=""):
        for node in items:
            if isinstance(node, ast.ClassDef):
                result.definitions.append(Definition(node.name, owner, node.lineno, node.lineno))
                if not owner:
                    visit(node.body, node.name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                decorators = {ast.unparse(d).split(".")[-1] for d in node.decorator_list}
                kind = next((k for k in ("overload", "property", "setter") if k in decorators), "function")
                if not stub and kind == "function":
                    continue
                args = node.args
                positional = args.posonlyargs + args.args
                required = len(positional) - len(args.defaults)
                pairs = [(a, i >= required) for i, a in enumerate(positional)]
                if owner and pairs and pairs[0][0].arg in ("self", "cls"):
                    pairs.pop(0)
                if args.vararg:
                    pairs.append((args.vararg, True))
                pairs.extend((a, v is not None) for a, v in zip(args.kwonlyargs, args.kw_defaults))
                params = tuple((a.arg, ast.unparse(a.annotation) if a.annotation else "", opt) for a, opt in pairs)
                end = max(node.lineno, node.body[0].lineno - 1)
                if node.returns:
                    end = max(end, node.returns.end_lineno)
                if isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and (
                        node.body[0].value.value is Ellipsis):
                    end = node.body[0].lineno
                result.definitions.append(Definition(node.name, owner, node.lineno, end, kind, params))
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                result.definitions.append(Definition(node.target.id, owner, node.lineno, node.end_lineno, "field"))
            elif isinstance(node, ast.Assign) and stub and isinstance(node.targets[0], ast.Name):
                result.definitions.append(Definition(node.targets[0].id, owner, node.lineno, node.end_lineno))
            elif isinstance(node, ast.ImportFrom) and not owner:
                module = "." * node.level + (node.module or "")
                for item in node.names:
                    result.exports.append((item.asname or item.name, module, item.name))

    visit(ast.parse(text).body)
    return result


def _typescript(text):
    from pmap.langs.base import parser_for

    root = parser_for("typescript").parse(text.encode()).root_node
    result = Surface()
    imports = {}

    def value(node):
        return node.text.decode().strip("'\"") if node else ""

    def name(node):
        return value(node.child_by_field_name("name"))

    def visit(node, owner=""):
        kind = node.type
        if kind in ("export_statement", "import_statement"):
            module = value(node.child_by_field_name("source"))
            declaration = node.child_by_field_name("declaration")
            if declaration:
                if any(c.type == "default" for c in node.children) and name(declaration):
                    result.exports.append(("default", "", name(declaration)))
                visit(declaration)
                return
            for clause in node.named_children:
                if clause.type == "import_clause":
                    for part in clause.named_children:
                        if part.type == "named_imports":
                            for spec in part.named_children:
                                imports[value(spec.child_by_field_name("alias")) or name(spec)] = (module, name(spec))
                elif clause.type == "export_clause":
                    for spec in clause.named_children:
                        remote = name(spec)
                        if remote:
                            public = value(spec.child_by_field_name("alias")) or remote
                            result.exports.append((public, module, remote))
            if module and any(c.type == "*" for c in node.children):
                result.exports.append(("*", module, "*"))
            return
        if kind in ("ambient_declaration", "lexical_declaration", "variable_declaration"):
            for child in node.named_children:
                visit(child, owner)
            return
        first, last = node.start_point[0] + 1, node.end_point[0] + 1
        key = name(node)
        if not key:
            return
        if kind in ("class_declaration", "abstract_class_declaration", "interface_declaration", "type_alias_declaration"):
            result.definitions.append(Definition(key, owner, first, first))
            body = node.child_by_field_name("body") or node.child_by_field_name("value")
            if body and not owner and body.type in ("object_type", "interface_body", "class_body"):
                for child in body.named_children:
                    visit(child, key)
        elif kind in ("function_signature", "method_signature", "abstract_method_signature"):
            args = node.child_by_field_name("parameters")
            params = []
            for part in args.named_children if args else ():
                if part.type in ("optional_parameter", "required_parameter"):
                    label = value(part.child_by_field_name("pattern"))
                    annotation = value(part.child_by_field_name("type")).lstrip(": ")
                    params.append((label, annotation, part.type == "optional_parameter" or label.startswith("...")))
            roles = {"get": "property", "set": "setter"}
            role = next((roles[c.type] for c in node.children if c.type in roles), "overload")
            result.definitions.append(Definition(key, owner, first, last, role, tuple(params)))
        elif kind in ("property_signature", "public_field_definition", "variable_declarator"):
            result.definitions.append(Definition(key, owner, first, last, "field"))

    for item in root.named_children:
        visit(item)
    result.exports = [(public, module, remote) if module else
                      (public, *imports.get(remote, ("", remote))) for public, module, remote in result.exports]
    return result


def parse(path, lines):
    text = "\n".join(lines)
    try:
        if path.endswith((".py", ".pyi")):
            return _python(text, path.endswith(".pyi"))
        return _typescript(text)
    except (ImportError, SyntaxError, RecursionError, ValueError, OverflowError):
        return Surface()


def _value_score(arg, annotation):
    """Literal discriminants outweigh broad types. Unknown expressions are neutral."""
    if not annotation:
        return 0
    literals = re.findall(r"""['"]([^'"]*)['"]""", annotation)
    if arg.startswith(("'", '"')):
        if literals:
            return 15 if arg[1:-1] in literals else -8
        types = ("str", "string")
    elif arg in ("True", "False", "true", "false"):
        if arg in annotation:
            return 12
        types = ("bool", "boolean")
    elif re.fullmatch(r"-?\d+(?:\.\d+)?", arg):
        if re.search(r"\bLiteral\[|^\d+$", annotation):
            return 12 if re.search(r"\b" + re.escape(arg) + r"\b", annotation) else -8
        types = ("int", "float", "number")
    elif arg.startswith(("b'", 'b"')):
        types = ("bytes",)
    elif arg in ("None", "null", "undefined"):
        types = (arg,)
    else:
        return 0
    return 7 if set(types).intersection(re.findall(r"\w+", annotation)) else 0


def overload_score(definition, calls, words):
    params = definition.params
    scores = []
    for call in calls:
        args = [s.strip() for s in call.split(",")] if call.strip() else []
        score = 4 if sum(not opt for _, _, opt in params) <= len(args) <= len(params) else -4
        for i, arg in enumerate(args):
            keyword = re.match(r"(\w+)\s*=(?!=)\s*(.*)", arg)
            if keyword:
                annotation = next((t for n, t, _ in params if n == keyword[1]), None)
                score += 6 if annotation is not None else -6
                arg = keyword[2]
            else:
                annotation = params[i][1] if i < len(params) else None
            score += _value_score(arg, annotation)
        scores.append(score)
    clues = {v for n, t, _ in params for v in [n, *re.findall(r"\w+", t)] if v in words}
    return max(scores, default=0) + min(3, len(clues))
