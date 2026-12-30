"""Reads the source of an app: which parts of it a test request passes through, and so which changes it can meet.

This is worked out from the code alone, so nothing that an error, a description or a question says can change it. It
knows Python with routes written as decorators (FastAPI, Flask), and settings in JSON. Of anything else it says that it
does not know, and then every change can have to do with every request."""

from __future__ import annotations

import ast
import builtins
import difflib
import io
import json
import re
import tokenize
from collections.abc import Iterable
from functools import cache, cached_property
from pathlib import PurePath

from .remains import FUNCTIONS, Part, remains

METHODS = {"get", "post", "put", "delete", "patch", "head", "options"}


class Source:
    """One version of an app."""

    def __init__(self, files: dict[str, str]):
        self.files = files
        self.unreadable: set[str] = set()  # Python cannot read these, so the version does not start
        self._nodes: dict[Part, list[ast.AST]] = {}
        self._means: dict[str, dict[str, Part]] = {}  # what a name stands for, by file
        self._imports: dict[
            str, dict[str, str]
        ] = {}  # where a name comes from that is not from the app itself
        self.settings: dict[Part, object] = {}  # what stands in its JSON files, by file and name
        modules = {PurePath(name).stem: name for name in files if name.endswith(".py")}
        for name, text in files.items():
            if name.endswith(".json"):
                self._read_settings(name, text)
            elif name.endswith(".py"):
                self._read_python(name, text, modules)

    def _read_settings(self, name: str, text: str) -> None:
        try:
            found = json.loads(text)
        except ValueError:
            self.unreadable.add(name)
            return
        if isinstance(found, dict):
            self.settings |= {(name, key): value for key, value in found.items()}

    def _read_python(self, name: str, text: str, modules: dict[str, str]) -> None:
        means, imports = self._means.setdefault(name, {}), self._imports.setdefault(name, {})
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            self.unreadable.add(name)
            return
        for node in tree.body:
            if isinstance(node, ast.Import):
                for a in node.names:
                    if file := modules.get(a.name.rsplit(".", 1)[-1]):
                        means[a.asname or a.name.split(".")[0]] = (file, "")
                    else:
                        imports[a.asname or a.name.split(".")[0]] = a.name
            elif isinstance(node, ast.ImportFrom):
                file = modules.get((node.module or "").rsplit(".", 1)[-1])
                for a in node.names:
                    if file or (not node.module and a.name in modules):
                        means[a.asname or a.name] = (file, a.name) if file else (modules[a.name], "")
                    else:
                        imports[a.asname or a.name] = f"{node.module}.{a.name}"
            elif named := _names_of(node):
                for each in named:
                    means[each] = (name, each)
                    self._nodes.setdefault((name, each), []).append(node)
            elif not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)):  # no docstring
                self._nodes.setdefault((name, ""), []).append(node)

    # -- what uses what --------------------------------------------------------------------------------------------
    @cached_property
    def _other_files(self) -> dict[str, str]:
        return {PurePath(name).name: name for name in self.files if not name.endswith(".py")}

    def _used_by(self, part: Part) -> set[Part]:
        found: set[Part] = set()
        for node in (n for top in self._nodes.get(part, ()) for n in ast.walk(top)):
            means = self._means.get(part[0], {})
            if isinstance(node, ast.Name) and node.id in means:
                found.add(means[node.id])
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                module = means.get(node.value.id)
                if module and not module[1]:
                    found.add((module[0], node.attr))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                found |= {s for s in self.settings if s[1] == node.value}
                if file := self._other_files.get(PurePath(node.value).name):
                    found.add((file, ""))
        return found - {part}

    def _all_behind(self, parts: Iterable[Part]) -> list[Part]:
        """These parts and everything that they use, the nearest first."""
        found = list(dict.fromkeys(parts))
        for part in found:  # it grows while we go through it
            found += sorted(self._used_by(part) - set(found))
        return found

    # -- requests --------------------------------------------------------------------------------------------------
    @cached_property
    def _routes(self) -> list[tuple[str, str, Part]]:
        """Each address that has code: the method, the pattern of the address, and the function."""
        found = []
        for part, nodes in self._nodes.items():
            for how, args in (d for node in nodes for d in _decorators(node)):
                if not (args and args[0].startswith("/")):
                    continue
                pattern = re.sub(r"\\\{.*?\\\}|<.*?>", "[^/]+", re.escape(args[0]))
                methods = [how] if how in METHODS else [a.lower() for a in args[1:]] or ["get"]
                found += [(method, pattern, part) for method in methods]
        return found

    @cached_property
    def _for_all(self) -> list[Part]:
        """What runs for every request, and what a file starts when it is loaded."""
        routes = {part for *_, part in self._routes}
        hooks = [
            part
            for part, nodes in self._nodes.items()
            if part not in routes and any(_belongs_to(node, self._means[part[0]]) for node in nodes)
        ]
        return hooks + [part for part in self._nodes if not part[1]]

    def handler(self, route: str) -> Part | None:
        """The function that answers a test request like GET /books/{id}. None if this version has none for it."""
        method, address = route.split(" ", 1)
        address = re.sub(r"\{\w+\}", "1", address.split("?")[0])
        for how, pattern, part in self._routes:
            if how == method.lower() and re.fullmatch(pattern, address):
                return part
        return None

    def takes(self, route: str) -> bool:
        """Whether this version has code for a test request, and that code knows the values that stand in its address."""
        handler, given = self.handler(route), re.findall(r"[?&](\w+)=", route)
        if not handler:
            return False
        names = {a.arg for node in self._nodes[handler] for a in ast.walk(node) if isinstance(a, ast.arg)}
        texts = {
            n.value for node in self._nodes[handler] for n in ast.walk(node) if isinstance(n, ast.Constant)
        }
        return set(given) <= names | texts

    def passes(self, route: str) -> list[Part]:
        """The parts that a test request passes through, the nearest first. None at all if it has no code here."""
        handler = self.handler(route)
        return self._all_behind([handler, *self._for_all]) if handler else []

    # -- what outlives a request -----------------------------------------------------------------------------------
    @cached_property
    def _remains(self) -> dict[Part, tuple[set[Part], set[Part]]]:
        return remains(self._nodes, self._means)

    def uses(self, route: str) -> set[Part]:
        """What a test request finds there that is older than it: a list, a lock, the database."""
        return {thing for part in self.passes(route) for thing in self._remains.get(part, ((), ()))[0]}

    def leaves(self, route: str) -> set[Part]:
        """What of it may be another one when it is over."""
        return {thing for part in self.passes(route) for thing in self._remains.get(part, ((), ()))[1]}

    # -- what is not there -----------------------------------------------------------------------------------------
    @cached_property
    def _lacking(self) -> dict[Part, list[str]]:
        """What is used and does not exist, by the part that uses it."""
        found = {
            (file, ""): [f"nobody can read {file}, because of a mistake in how it is written"]
            for file in self.unreadable
        }
        for file, means in self._means.items():
            if file in self.unreadable:
                continue
            asked = [
                part for part in means.values() if part[0] != file and part[1] and not self._defines(*part)
            ]
            if asked:
                found[file, ""] = [f"nothing in {part[0]} is called {part[1]}" for part in asked]
            everywhere = ast.walk(ast.parse(self.files[file]))
            known = (
                {name for node in everywhere for name in _bound_by(node)} | set(dir(builtins)) | {"__file__"}
            )
            for part, nodes in self._nodes.items():
                if part[0] == file and (
                    gone := [x for top in nodes for x in self._not_there(top, file, known)]
                ):
                    found[part] = found.get(part, []) + gone
        return found

    def _not_there(self, top: ast.AST, file: str, known: set[str]) -> Iterable[str]:
        means = self._means[file]
        for node in ast.walk(top):
            if isinstance(node, ast.Name) and node.id not in known:
                yield f"nothing in {file} is called {node.id}"
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                there = means.get(node.value.id)
                if there and not there[1] and not self._defines(there[0], node.attr):
                    yield f"nothing in {there[0]} is called {node.attr}"
            elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
                yield from self._no_such_setting(means.get(node.value.id), node.slice)

    @cached_property
    def mentions(self) -> set[str]:
        """Every name that stands somewhere in the code or in the settings."""
        code = [without_comments(file, text) for file, text in self.files.items()]
        return {word for lines in code for line in lines for word in re.findall(r"\w+", line)}

    def missing(self) -> list[str]:
        """Names that the code uses and that nobody defines: a function, something of another file, a setting."""
        return list(dict.fromkeys(text for texts in self._lacking.values() for text in texts))

    def lacks(self, routes: Iterable[str]) -> list[str]:
        """The same, but only what these test requests come across. Without any, what the app needs to start."""
        starting = [
            part for part, nodes in self._nodes.items() if not all(isinstance(n, FUNCTIONS) for n in nodes)
        ]
        first = [(file, "") for file in self._means] + [(file, "") for file in self.unreadable] + starting
        parts = [part for route in routes for part in self.passes(route)] or self._all_behind(first)
        return list(dict.fromkeys(text for part in parts for text in self._lacking.get(part, ())))

    def _defines(self, file: str, name: str) -> bool:
        return file in self.unreadable or name in self._means.get(file, {name: None})

    def _no_such_setting(self, part: Part | None, key: ast.AST) -> list[str]:
        """Of SETTINGS["PRICE"], if SETTINGS is read from a file and there is no PRICE in it."""
        if not part or not (isinstance(key, ast.Constant) and isinstance(key.value, str)):
            return []
        while (there := self._means.get(part[0], {}).get(part[1], part)) != part:  # it came from another file
            part = there
        read_from = {file for file, name in self._used_by(part) if not name and file.endswith(".json")}
        if len(self._nodes.get(part, ())) != 1 or len(read_from) != 1:
            return []
        [file] = read_from
        keys = {name for where, name in self.settings if where == file}
        return [f"{file} has no {key.value}"] if keys and key.value not in keys else []

    # -- the text --------------------------------------------------------------------------------------------------
    def lines_of(self, part: Part) -> tuple[int, int] | None:
        """Where a part stands: its first and its last line, counted from 1."""
        nodes = self._nodes.get(part)
        if not nodes or not part[1]:
            return None
        first = min(n.lineno for node in nodes for n in (node, *getattr(node, "decorator_list", ())))
        return first, max(node.end_lineno for node in nodes)

    def part_at(self, file: str, line: int) -> Part | None:
        for part in self._nodes:
            if part[0] == file and (place := self.lines_of(part)) and place[0] <= line <= place[1]:
                return part
        return None

    def meaning(self, part: Part) -> object:
        """What a part does, without its comments and without how it is laid out. Nothing if it is not there."""
        if part in self.settings:
            return self.settings[part]
        if part[0] in self._other_files.values() and not part[1]:
            return self.files[part[0]]
        nodes, comes_from = (
            self._nodes.get(part, ()),
            self._imports.get(part[0], {}) | self._means.get(part[0], {}),
        )
        used = {n.id for node in nodes for n in ast.walk(node) if isinstance(n, ast.Name)}
        return [ast.dump(node) for node in nodes], {
            name: comes_from[name] for name in used & comes_from.keys()
        }

    def parts_in(self, file: str) -> set[Part]:
        inside = {part for part in (*self._nodes, *self.settings) if part[0] == file}
        return inside | ({(file, "")} if file in self._other_files.values() else set())


def _names_of(node: ast.AST) -> list[str]:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    targets = node.targets if isinstance(node, ast.Assign) else [node.target] if _is_value(node) else []
    return [t.id for target in targets for t in ast.walk(target) if isinstance(t, ast.Name)]


def _bound_by(node: ast.AST) -> list[str]:
    """The names that this piece of code gives a meaning to, wherever it stands."""
    if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
        return [node.id]
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler)):
        return [node.name] if node.name else []
    if isinstance(node, ast.arg):
        return [node.arg]
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return [(a.asname or a.name).split(".")[0] for a in node.names]
    if isinstance(node, (ast.MatchAs, ast.MatchStar)):
        return [node.name] if node.name else []
    return []


def _is_value(node: ast.AST) -> bool:
    return isinstance(node, (ast.AnnAssign, ast.AugAssign))


def _decorators(node: ast.AST) -> list[tuple[str, list[str]]]:
    """Of a function: what each decorator is called, and the texts it was given: get, ["/books/{id}"]."""
    found = []
    for d in getattr(node, "decorator_list", ()):
        if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute):
            inside = [n for a in (*d.args, *(k.value for k in d.keywords)) for n in ast.walk(a)]
            texts = [n.value for n in inside if isinstance(n, ast.Constant) and isinstance(n.value, str)]
            found.append((d.func.attr, texts))
    return found


def _belongs_to(node: ast.AST, means: dict[str, Part]) -> bool:
    """A function that is handed to something of the app itself, such as @app.middleware("http")."""
    for d in getattr(node, "decorator_list", ()):
        call = d.func if isinstance(d, ast.Call) else d
        if isinstance(call, ast.Attribute) and isinstance(call.value, ast.Name) and call.value.id in means:
            return True
    return False


def changed_parts(old: Source, new: Source, file: str) -> set[Part]:
    """The parts of a file that do something else in the new version."""
    return {p for p in old.parts_in(file) | new.parts_in(file) if old.meaning(p) != new.meaning(p)}


def can_meet(old: Source, new: Source, file: str, routes: Iterable[str]) -> set[str]:
    """The test requests that the change of a file can have to do with, because in one of the two versions they pass
    through what is not the same. Where that cannot be told, it is all of them."""
    routes = set(routes)
    if file in old.unreadable | new.unreadable:
        return routes
    changed = changed_parts(old, new, file)
    named = {p for p in changed if p[1]}
    if not changed:
        return set()  # only comments, or an import that nothing uses
    if (file, "") in changed and file.endswith(".py"):
        return routes  # it runs when the app starts
    if not file.endswith(".py"):
        known = {s for source in (old, new) for part in source._nodes for s in source._used_by(part)}
        changed = {p if p in known else (file, "") for p in named} or {(file, "")}
        if not changed & known:
            return routes  # no code mentions it
    behind_all = {p for source in (old, new) for p in source._all_behind(source._for_all)}
    if changed & behind_all:
        return routes
    return {
        route
        for route in routes
        if not (old.handler(route) or new.handler(route))
        or changed & {*old.passes(route), *new.passes(route)}
    }


def can_reach(old: Source, new: Source, file: str, routes: Iterable[str]) -> set[str]:
    """The same, and the requests that use something that one of these leaves behind."""
    met = can_meet(old, new, file, routes)
    left = {thing for source in (old, new) for route in met for thing in source.leaves(route)}
    return met | {route for route in routes if any(left & source.uses(route) for source in (old, new))}


def written(old: str, new: str) -> set[int]:
    """The numbers of the lines that are new or changed in the new text, counted from 1."""
    same = difflib.SequenceMatcher(None, old.splitlines(), new.splitlines(), autojunk=False)
    return {j + 1 for how, _, _, j1, j2 in same.get_opcodes() if how != "equal" for j in range(j1, j2)}


# -- how it reads ------------------------------------------------------------------------------------------------------
@cache
def without_comments(file: str, text: str) -> tuple[str, ...]:
    """The lines of a file without its comments and descriptions of functions. They never run, so they cannot break
    anything, and whoever wants to talk an AI into something can write what they like there."""
    lines = text.split("\n")
    if file.endswith(".py"):
        try:
            for t in tokenize.generate_tokens(io.StringIO(text).readline):
                if t.type == tokenize.COMMENT:
                    row, column = t.start
                    lines[row - 1] = lines[row - 1][:column].rstrip()
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
                    for row in range(node.lineno - 1, node.end_lineno):
                        lines[row] = ""
        except (tokenize.TokenError, SyntaxError, ValueError):
            lines = [re.sub(r"^\s*#.*|\s#\s.*", "", line) for line in lines]
    elif not file.endswith(".json"):
        lines = [re.sub(r"^\s*(?:#|//|/\*|\*|<!--).*", "", line) for line in lines]
    return tuple(lines)
