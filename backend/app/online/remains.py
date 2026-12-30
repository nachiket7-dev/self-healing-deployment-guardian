"""What outlives a request: a value of the app that it changes, a lock that it takes, a row in the database.

A request can break because an earlier one left something behind, although it runs through none of the changes itself.
This is worked out from the code alone, and it errs on the side of too much."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable

# A file, and a function, class, value or setting in it. No name: what runs when it is loaded.
Part = tuple[str, str]
DATABASE, FILES = ("", "the database"), ("", "stored files")
SQL = re.compile(
    r"(?i)^\s*(?:(select|with|explain)|insert|update|delete|replace|create|drop|alter|begin|pragma|vacuum)\b"
)
# Calls that only look at a value. Any other one may change it.
ONLY_LOOKS = set(
    """get items keys values copy index count startswith endswith strip lstrip rstrip split rsplit splitlines join lower
    upper title capitalize casefold replace format zfill isdigit isalpha isalnum encode decode match fullmatch search
    findall finditer sub hexdigest digest hex isoformat strftime total_seconds date time weekday timestamp read_text
    read_bytes exists is_file is_dir with_name with_suffix resolve qsize empty full locked union intersection difference
    issubset issuperset most_common elements total""".split()
)
CHANGES_ITS_FIRST = {
    "heappush",
    "heappop",
    "heapreplace",
    "heappushpop",
    "insort",
    "insort_left",
    "insort_right",
}
HANDS_ON = {
    "next",
    "iter",
    "list",
    "sorted",
    "reversed",
    "tuple",
    "set",
    "filter",
    "min",
    "max",
    "closing",
    "zip",
}
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def remains(
    nodes: dict[Part, list[ast.AST]], means: dict[str, dict[str, Part]]
) -> dict[Part, tuple[set, set]]:
    """For each function of an app: what it uses that outlives it, and what of that it may change. `nodes` is the code
    of each part of the app, and `means` what each name stands for, by file."""
    return _Remains(nodes, means).all()


class _Remains:
    def __init__(self, nodes: dict[Part, list[ast.AST]], means: dict[str, dict[str, Part]]):
        self.means = means
        self.functions = {
            part: [n for n in tops if isinstance(n, FUNCTIONS)] for part, tops in nodes.items() if part[1]
        }
        self.values = {part for part, tops in self.functions.items() if not tops and _is_value(nodes[part])}
        # What the names inside a function, and what it gives back, can be a piece of. A function can use one that stands
        # further down, so this is worked out in a few rounds.
        self.names: dict[Part, dict[str, set[Part]]] = {part: {} for part in self.functions}
        self.gives: dict[Part, set[Part]] = {part: set() for part in self.functions}
        for _ in range(4):
            for part, node in self._inside():
                for target, value in _given(node):
                    for name in _names_made(target):
                        self.names[part].setdefault(name, set()).update(self.behind(value, part))
                if isinstance(node, (ast.Return, ast.Yield)) and node.value:
                    self.gives[part] |= self.behind(node.value, part)

    def _inside(self) -> Iterable[tuple[Part, ast.AST]]:
        for part, tops in self.functions.items():
            for node in (n for top in tops for statement in top.body for n in ast.walk(statement)):
                yield part, node

    def all(self) -> dict[Part, tuple[set[Part], set[Part]]]:
        found: dict[Part, tuple[set[Part], set[Part]]] = {part: (set(), set()) for part in self.functions}
        for part, node in self._inside():
            uses, changes = found[part]
            uses |= self.behind(node, part) if isinstance(node, (ast.Name, ast.Attribute)) else set()
            changes |= self._changed(node, part)
            for thing, writes in _stored(node):
                uses.add(thing)
                changes |= {thing} if writes else set()
        return found

    def _changed(self, node: ast.AST, part: Part) -> set[Part]:
        """X[...] = 1, X.append(1), with X, global X. Also by another name: film = FILMS[3], then film["seats"] = 0."""
        match node:
            case ast.Subscript(ctx=ast.Store() | ast.Del()) | ast.Attribute(ctx=ast.Store() | ast.Del()):
                return self.behind(node.value, part)
            case ast.With() | ast.AsyncWith():
                return {v for item in node.items for v in self.behind(item.context_expr, part)}
            case ast.Global():
                return {(part[0], name) for name in node.names} & self.values
            case ast.Call(func=ast.Attribute(attr=how)):
                # A queue gives something away: queue.get() has nothing to look for, and books.get(3) has.
                looks = how in ONLY_LOOKS and (how != "get" or node.args)
                changed = set() if looks else self.behind(node.func.value, part)
            case ast.Call(func=ast.Name(id=how)):
                changed = set()
            case _:
                return set()
        return changed | (
            self.behind(node.args[0], part) if how in CHANGES_ITS_FIRST and node.args else set()
        )

    def behind(self, node: ast.AST, part: Part) -> set[Part]:
        """The values of the app that this expression can be a piece of. What is worked out from one is not."""
        match node:
            case ast.Name(id=name):
                if name in self.names[part]:
                    return self.names[part][name]
                return self._value(self.means.get(part[0], {}).get(name))
            case ast.Attribute(value=ast.Name(id=name), attr=attr) if (
                there := self.means.get(part[0], {}).get(name)
            ) and not there[1]:
                return self._value((there[0], attr))
            case ast.Attribute() | ast.Subscript() | ast.Starred() | ast.Await() | ast.NamedExpr():
                return self.behind(node.value, part)
            case ast.Call(func=ast.Name(id=name)) if name in HANDS_ON:
                return self._any(node.args, part)
            case ast.Call(func=func):
                if (called := self._called(func, part)) in self.gives:
                    return self.gives[called]
                return self.behind(func.value, part) if isinstance(func, ast.Attribute) else set()
            case ast.IfExp():
                return self._any([node.body, node.orelse], part)
            case ast.BoolOp(values=several) | ast.Dict(values=several):
                return self._any(several, part)
            case ast.Tuple(elts=several) | ast.List(elts=several) | ast.Set(elts=several):
                return self._any(several, part)
            case ast.ListComp() | ast.SetComp() | ast.GeneratorExp():
                return self.behind(node.elt, part)
        return set()

    def _any(self, several: list, part: Part) -> set[Part]:
        return {v for node in several if node for v in self.behind(node, part)}

    def _called(self, func: ast.AST, part: Part) -> Part | None:
        means = self.means.get(part[0], {})
        match func:
            case ast.Name(id=name):
                return self._first(means.get(name))
            case ast.Attribute(value=ast.Name(id=name), attr=attr) if (
                there := means.get(name)
            ) and not there[1]:
                return self._first((there[0], attr))
        return None

    def _value(self, part: Part | None) -> set[Part]:
        return {first} if (first := self._first(part)) in self.values else set()

    def _first(self, part: Part | None) -> Part | None:
        """Where something was made that came here through other files."""
        for _ in range(9):
            if not part or (there := self.means.get(part[0], {}).get(part[1], part)) == part:
                break
            part = there
        return part


def _is_value(tops: list[ast.AST]) -> bool:
    return any(isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)) for n in tops)


def _names_made(target: ast.AST) -> list[str]:
    return [n.id for n in ast.walk(target) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)]


def _given(node: ast.AST) -> list[tuple[ast.AST, ast.AST]]:
    """The names that get a value here, and that value."""
    match node:
        case ast.Assign():
            return [(target, node.value) for target in node.targets]
        case ast.AnnAssign() | ast.NamedExpr() if node.value:
            return [(node.target, node.value)]
        case ast.For() | ast.AsyncFor() | ast.comprehension():
            return [(node.target, node.iter)]
        case ast.With() | ast.AsyncWith():
            return [(item.optional_vars, item.context_expr) for item in node.items if item.optional_vars]
    return []


def _stored(node: ast.AST) -> Iterable[tuple[Part, bool]]:
    """Whether this works with the database or with files, and whether it writes there."""
    match node:
        case ast.Constant(value=str(text)) if sql := SQL.match(text):
            yield DATABASE, not sql[1]
        case ast.Call(func=ast.Name(id="open")):
            ways = [
                a.value
                for a in (*node.args[1:], *(k.value for k in node.keywords))
                if isinstance(a, ast.Constant)
            ]
            yield (
                FILES,
                any(re.fullmatch(r"[rwaxbt+]+", str(way)) and re.search(r"[wax+]", str(way)) for way in ways),
            )
        case ast.Attribute(attr="read_text" | "read_bytes"):
            yield FILES, False
        case ast.Attribute(attr="write_text" | "write_bytes" | "unlink"):
            yield FILES, True
