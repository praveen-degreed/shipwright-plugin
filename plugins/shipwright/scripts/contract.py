"""Payload contract per hop: what data a .NET caller sends to a Python route, field by field, against what the Python request model declares. No model calls. Stdlib only.

Why: a layer can only use a value its neighbour hands it. A field that exists on the .NET type but not on the Python model is dropped on the wire, and the
reverse is a field Python expects that .NET never sends. `trace find` prints this under each chain that has both a .NET use of a route constant and a Python route.

It is a regex reader like routemap.py: types it cannot find are listed, never guessed. Nested types are followed to a small depth."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gitref  # noqa: E402

MAX_DEPTH = 3
PRIMITIVES = {"string", "int", "long", "bool", "decimal", "double", "float", "short", "byte", "char", "object", "dynamic", "datetime", "datetimeoffset", "guid", "timespan",
              "task", "void", "var", "list", "ienumerable", "icollection", "ilist", "dictionary", "idictionary", "hashset", "array", "nullable", "cancellationtoken",
              "ilogger", "str", "float", "dict", "optional", "any", "union", "literal", "set", "tuple", "none", "bytes", "uuid", "date", "datetime", "request"}
NET_SKIP_PARAM = {"cancellationtoken", "ilogger", "string", "int", "long", "bool", "httpmethod"}


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _balanced(text: str, open_at: int, o="{", c="}") -> str:
    depth = 0
    for i in range(open_at, len(text)):
        if text[i] == o:
            depth += 1
        elif text[i] == c:
            depth -= 1
            if depth == 0:
                return text[open_at + 1:i]
    return text[open_at + 1:]


def _grep_files(root: Path, pattern: str, glob: str) -> list:
    try:
        r = subprocess.run(["git", "grep", "-l", "-E", pattern, "--", glob], cwd=str(root), capture_output=True, text=True, timeout=60)
        if r.returncode in (0, 1):
            return [x for x in r.stdout.splitlines() if x]
    except (OSError, subprocess.SubprocessError):
        pass
    return []


def _idents(type_text: str) -> list:
    return [t for t in re.findall(r"[A-Za-z_]\w*", type_text) if t.lower() not in PRIMITIVES]


class Contract:
    def __init__(self, net_root: Path, py_root: Path):
        self.net_root, self.py_root = gitref.as_tree(net_root), gitref.as_tree(py_root)
        self._net, self._py = {}, {}

    # ------------------------------------------------------------ .NET
    def net_class(self, name: str):
        if name in self._net:
            return self._net[name]
        found = None
        for f in self.net_root.grep_regex_files(r"(class|record|struct)[[:space:]]+%s([^A-Za-z0-9_]|$)" % re.escape(name), "*.cs"):
            text = self.net_root.read(f)
            m = re.search(r"\b(?:class|record|struct)\s+%s\b([^{;]*)([{;])" % re.escape(name), text)
            if not m:
                continue
            props, bases = [], []
            head = m.group(1)
            pm = re.match(r"\s*(?:<[^>]*>)?\s*\(([^)]*)\)", head)          # positional record
            if pm:
                for p in pm.group(1).split(","):
                    parts = p.split()
                    if len(parts) >= 2:
                        props.append((parts[-1], " ".join(parts[:-1])))
            bm = re.search(r":\s*([\w<>,.\s]+)", head)
            if bm:
                bases = [b for b in _idents(bm.group(1)) if not b.startswith("I") or len(b) < 3 or not b[1].isupper()]
            if m.group(2) == "{":
                body = _balanced(text, m.end() - 1)
                for pm2 in re.finditer(r"public\s+(?:virtual\s+|required\s+|override\s+)*([\w<>\[\],.?\s]+?)\s+(\w+)\s*\{\s*(?:get|init)", body):
                    props.append((pm2.group(2), pm2.group(1)))
            found = {"file": f, "line": text[:m.start()].count("\n") + 1, "props": props, "bases": bases}
            break
        self._net[name] = found
        return found

    def net_tree(self, name: str, depth=0, seen=()):
        info = self.net_class(name)
        if not info:
            return None
        tree = {}
        for base in info["bases"]:
            b = self.net_tree(base, depth, seen + (name,)) if base not in seen and base != name else None
            if b:
                tree.update(b)
        for prop, typ in info["props"]:
            kids = None
            if depth < MAX_DEPTH:
                for t in _idents(typ):
                    if t not in seen and t != name:
                        kids = self.net_tree(t, depth + 1, seen + (name,))
                        if kids:
                            break
            tree[_norm(prop)] = {"name": prop, "kids": kids}
        return tree

    def net_payload_type(self, file: str, line: int):
        """The type of the argument a .NET method sends at a route-constant use: a parameter of the enclosing method that is passed to the call below the use."""
        lines = self.net_root.read(file).splitlines()
        sig_at = None
        for i in range(min(line, len(lines)) - 1, -1, -1):
            if re.match(r"\s*(?:public|private|protected|internal)\b[^=;]*\(", lines[i]):
                sig_at = i
                break
        if sig_at is None:
            return None
        sig = " ".join(l.strip() for l in lines[sig_at:sig_at + 6])
        m = re.search(r"\((.*?)\)\s*(?:\{|where|=>|$)", sig)
        if not m:
            return None
        params, depth, cur = [], 0, ""
        for ch in m.group(1):
            depth += ch in "<(["
            depth -= ch in ">)]"
            if ch == "," and depth == 0:
                params.append(cur)
                cur = ""
            else:
                cur += ch
        params.append(cur)
        call = " ".join(lines[line - 1:line + 8])
        for p in params:
            parts = re.sub(r"=.*$", "", p).split()
            if len(parts) >= 2 and parts[-1] not in ("this",):
                ptype, pname = " ".join(parts[:-1]), parts[-1]
                ids = _idents(ptype)
                if ids and ids[0].lower() not in NET_SKIP_PARAM and re.search(r"\b%s\b" % re.escape(pname), call):
                    return ids[0]
        return None

    # ------------------------------------------------------------ Python
    def py_class(self, name: str):
        if name in self._py:
            return self._py[name]
        found = None
        for f in self.py_root.grep_regex_files(r"^class[[:space:]]+%s([^A-Za-z0-9_]|$)" % re.escape(name), "*.py"):
            lines = self.py_root.read(f).splitlines()
            for i, ln in enumerate(lines):
                m = re.match(r"class\s+%s\b\s*(?:\(([^)]*)\))?\s*:" % re.escape(name), ln)
                if not m:
                    continue
                fields, j = [], i + 1
                while j < len(lines) and (not lines[j].strip() or lines[j].startswith((" ", "\t"))):
                    fm = re.match(r"^ {4}([A-Za-z]\w*)\s*:\s*([^=]+?)\s*(?:=\s*(.*))?$", lines[j])
                    if fm and fm.group(1) != "model_config":
                        stmt, depth, k = fm.group(3) or "", (fm.group(3) or "").count("(") - (fm.group(3) or "").count(")"), j
                        while depth > 0 and k + 1 < len(lines):
                            k += 1
                            stmt += " " + lines[k].strip()
                            depth += lines[k].count("(") - lines[k].count(")")
                        al = re.search(r"alias\s*=\s*[\"'](\w+)[\"']", stmt)
                        fields.append((fm.group(1), al.group(1) if al else "", fm.group(2)))
                        j = k
                    j += 1
                found = {"file": f, "line": i + 1, "fields": fields, "bases": _idents(m.group(1) or "")}
                break
            if found:
                break
        self._py[name] = found
        return found

    def py_tree(self, name: str, depth=0, seen=()):
        info = self.py_class(name)
        if not info:
            return None
        tree = {}
        for base in info["bases"]:
            if base not in seen and base != name and base not in ("BaseModel", "Enum", "str"):
                b = self.py_tree(base, depth, seen + (name,))
                if b:
                    tree.update(b)
        for fname, alias, typ in info["fields"]:
            kids = None
            if depth < MAX_DEPTH:
                for t in _idents(typ):
                    if t not in seen and t != name:
                        kids = self.py_tree(t, depth + 1, seen + (name,))
                        if kids:
                            break
            entry = {"name": alias or fname, "kids": kids}
            tree[_norm(fname)] = entry
            if alias:
                tree[_norm(alias)] = entry
        return tree

    def py_body_type(self, file: str, line: int):
        """The request model of a FastAPI route: the first annotated parameter of the function below the decorator that is a class defined in the repo."""
        text = "\n".join(self.py_root.read(file).splitlines()[line - 1:line + 40])
        m = re.search(r"(?:async\s+)?def\s+\w+\s*\((.*?)\)\s*(?:->[^:]*)?:", text, re.DOTALL)
        if not m:
            return None
        for p in m.group(1).split(","):
            pm = re.match(r"\s*\w+\s*:\s*([A-Za-z_]\w*)", p)
            if pm and pm.group(1).lower() not in PRIMITIVES and self.py_class(pm.group(1)):
                return pm.group(1)
        return None


def diff(net: dict, py: dict, path="") -> dict:
    out = {"net_only": [], "py_only": []}
    for k, v in net.items():
        if k not in py:
            out["net_only"].append(path + v["name"])
        elif v["kids"] and py[k]["kids"]:
            sub = diff(v["kids"], py[k]["kids"], path + v["name"] + ".")
            out["net_only"] += sub["net_only"]
            out["py_only"] += sub["py_only"]
    seen = set()
    for k, v in py.items():
        if id(v) in seen:
            continue
        seen.add(id(v))
        if k not in net and not any(_norm(v["name"]) == nk for nk in net):
            out["py_only"].append(path + v["name"])
    return out


def payload_report(net_root, net_file: str, net_line: int, py_root, py_file: str, py_line: int, terms=()) -> dict:
    """The field comparison for one .NET send and one Python route; {} problems are reported in `note`."""
    c = Contract(net_root, py_root)
    nt, pt = c.net_payload_type(net_file, net_line), c.py_body_type(py_file, py_line)
    rep = {"net_type": nt, "py_type": pt, "net_only": [], "py_only": [], "note": ""}
    if not nt or not pt:
        rep["note"] = "could not resolve the %s type (%s)" % ("sent .NET" if not nt else "Python request", net_file + ":%s" % net_line if not nt else py_file + ":%s" % py_line)
        return rep
    ntree, ptree = c.net_tree(nt), c.py_tree(pt)
    if not ntree or not ptree:
        rep["note"] = "type found but its fields could not be read (%s / %s)" % (nt, pt)
        return rep
    d = diff(ntree, ptree)
    t = [x.lower() for x in terms if len(x) > 2]
    hit = lambda s: any(x in s.lower() for x in t)
    rep["net_only"] = sorted(d["net_only"], key=lambda s: (not hit(s), s))
    rep["py_only"] = sorted(d["py_only"], key=lambda s: (not hit(s), s))
    rep["net_loc"], rep["py_loc"] = (c.net_class(nt) or {}), (c.py_class(pt) or {})
    rep["terms"] = t
    return rep


def render_report(rep: dict, limit=25) -> str:
    if not rep:
        return ""
    if rep.get("note"):
        return "  payload: %s" % rep["note"]
    nl, pl = rep.get("net_loc") or {}, rep.get("py_loc") or {}
    out = ["  payload: .NET %s (%s:%s) -> Python %s (%s:%s)" % (rep["net_type"], nl.get("file"), nl.get("line"), rep["py_type"], pl.get("file"), pl.get("line"))]
    star = lambda s: "*" if any(x in s.lower() for x in rep.get("terms", [])) else " "
    for key, label in (("net_only", ".NET has, Python model does not declare (dropped on the wire)"), ("py_only", "Python expects, .NET type never sends")):
        items = rep[key]
        out.append("    %s: %s" % (label, "none" if not items else ""))
        out += ["      %s %s" % (star(i), i) for i in items[:limit]]
        if len(items) > limit:
            out.append("      ... %d more" % (len(items) - limit))
    return "\n".join(out)
