"""Cross-repo route map: the hops a request takes, found by reading the code, with no model calls. Stdlib only.

    shipwright trace routes [--repo NAME=PATH ...] [--out FILE]   index the routes and calls of the repos
    shipwright trace find QUERY [--index FILE]                    the chains through the repos for a path fragment or symbol

What it reads: Python FastAPI routers (with their include_router prefix chains), .NET attribute routes and minimal-API maps,
.NET route constants and where they are used, and Angular HTTP calls. It joins them by normalized path. It is a regex reader, not a
compiler: anything it cannot resolve is kept and flagged (`unresolved`), never guessed, and every hop carries file:line."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path, PurePosixPath

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gitref  # noqa: E402

SKIP_DIRS = {".git", "node_modules", "bin", "obj", "dist", ".nx", "venv", ".venv", "__pycache__", "tests", "test", "__tests__", "e2e", "coverage", ".angular"}
METHODS = ("get", "post", "put", "delete", "patch")
GATEWAY_PREFIXES = ("dgcb",)  # a gateway path segment that is not part of the service's own routes


def norm(path: str) -> str:
    """A comparable form: lower case, no query, every parameter as {}, no leading or trailing slash."""
    p = (path or "").split("?")[0].strip()
    p = re.sub(r"\$\{[^}]*\}|\{[^}]*\}|<[^>]*>|:\w+(?=/|$)|\[[^\]]*\]", "{}", p)
    p = re.sub(r"/+", "/", p).strip("/").lower()
    return p


def strip_gateway(n: str) -> str:
    parts = n.split("/")
    return "/".join(parts[1:]) if parts and parts[0] in GATEWAY_PREFIXES else n


def _files(root, exts: tuple, only: tuple = ()):
    """Relative paths (PurePosixPath) of the source files in a repo read through git at origin/main, or in a plain folder."""
    tree = gitref.as_tree(root)
    pre = tuple(o.strip("/") + "/" for o in only if tree.is_dir(o)) or ("",)
    for p in tree.paths():
        if not p.startswith(pre):
            continue
        parts = p.split("/")
        if any(d in SKIP_DIRS or d.startswith(".") for d in parts[:-1]):
            continue
        if parts[-1].endswith(exts) and not parts[-1].endswith((".spec.ts", ".test.ts", ".d.ts", "Tests.cs", "Test.cs")):
            yield PurePosixPath(p)


def _texts(root, files: list) -> dict:
    return gitref.as_tree(root).read_all([str(f) for f in files])


def _line(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _balanced(text: str, open_at: int) -> str:
    """The text inside the parentheses that open at `open_at`."""
    depth, i = 0, open_at
    while i < len(text):
        c = text[i]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return text[open_at + 1:i]
        i += 1
    return text[open_at + 1:]


def _rec(repo, kind, path, file, line, **kw) -> dict:
    d = {"repo": repo, "kind": kind, "path": path, "norm": norm(path), "file": file, "line": line}
    d.update(kw)
    return d


# ---------------------------------------------------------------- Python (FastAPI)
def py_routes(repo: str, root: Path) -> list:
    flist = list(_files(root, (".py",)))
    texts = _texts(root, flist)
    files = {f: texts[str(f)] for f in flist}
    rel = {f: str(f) for f in files}
    mods = {}  # dotted module -> file
    for f in files:
        parts = list(f.with_suffix("").parts)
        if parts and parts[-1] == "__init__":
            parts = parts[:-1]
        for i in range(len(parts)):
            mods.setdefault(".".join(parts[i:]), f)  # tolerate a source root such as backend/
    routers = {}  # (file, var) -> {"prefix", "line"}
    decs = []  # (file, var, method, path, line)
    includes = []  # (parent_file, parent_var, child_file, child_var, prefix)
    roots = set()  # (file, var) holding a FastAPI app
    root_path = {}  # (file, var) -> the app's root_path, where the whole service is mounted
    loops, lists = {}, {}  # file -> {loop var: list name}; (file, list name) -> item names
    imports = {}  # file -> {alias: (module, name)}
    for f, t in files.items():
        imp = imports.setdefault(f, {})
        for m in re.finditer(r"^[ \t]*from[ \t]+([\w.]+)[ \t]+import[ \t]+([^\n(]+|\([^)]*\))", t, re.M):
            for item in re.split(r",", m.group(2).strip("() \n")):
                bits = item.strip().split(" as ")
                if bits[0].strip():
                    imp[(bits[1] if len(bits) > 1 else bits[0]).strip()] = (m.group(1), bits[0].strip())
        for m in re.finditer(r"^[ \t]*for[ \t]+(\w+)[ \t]+in[ \t]+(\w+)[ \t]*:", t, re.M):
            loops.setdefault(f, {})[m.group(1)] = m.group(2)
        for m in re.finditer(r"^[ \t]*(\w+)[ \t]*(?::[^=\n]+)?=[ \t]*([\(\[])", t, re.M):
            body = _balanced(t, m.end() - 1)
            items = [x.strip() for x in body.split(",") if re.fullmatch(r"\s*[A-Za-z_]\w*\s*", x)]
            if items:
                lists.setdefault((f, m.group(1)), set()).update(items)
        for m in re.finditer(r"^[ \t]*(\w+)[ \t]*(?::[^=\n]+)?=[ \t]*(APIRouter|FastAPI)\(", t, re.M):
            args = _balanced(t, m.end() - 1)
            pm = re.search(r"prefix\s*=\s*['\"]([^'\"]*)['\"]", args)
            if m.group(2) == "FastAPI":
                roots.add((f, m.group(1)))
                rp = re.search(r"root_path\s*=\s*['\"]([^'\"]*)['\"]", args)
                if rp:
                    root_path[(f, m.group(1))] = rp.group(1)
            routers[(f, m.group(1))] = {"prefix": pm.group(1) if pm else "", "line": _line(t, m.start())}
        for m in re.finditer(r"^[ \t]*@(\w+)\.(get|post|put|delete|patch|websocket)\(\s*(?:path\s*=\s*)?['\"]([^'\"]*)['\"]", t, re.M):
            decs.append((f, m.group(1), m.group(2), m.group(3), _line(t, m.start())))
        for m in re.finditer(r"(\w+)\.include_router\(", t):
            args = _balanced(t, m.end() - 1)
            first = re.match(r"\s*([\w.]+)", args)
            if not first:
                continue
            pm = re.search(r"prefix\s*=\s*['\"]([^'\"]*)['\"]", args)
            names = [first.group(1)]
            loop_list = loops.get(f, {}).get(first.group(1))
            if loop_list and lists.get((f, loop_list)):
                names = sorted(lists[(f, loop_list)])  # a loop over a tuple of routers: every one is mounted
            for nm in names:
                includes.append((f, m.group(1), nm, pm.group(1) if pm else ""))

    def child_file(f, name):
        """Which (file, var) a name in `f` refers to: a router defined here, or one imported from another module."""
        if (f, name) in routers:
            return (f, name)
        mod = imports.get(f, {}).get(name.split(".")[0])
        if mod:
            target = mods.get(mod[0]) or mods.get(mod[0].split(".", 1)[-1])
            if target and (target, mod[1]) in routers:
                return (target, mod[1])
            if target and (target, "router") in routers and len(name.split(".")) == 1:
                return (target, "router")
        return None

    parents = {}  # child (file, var) -> [(parent (file, var), prefix)]
    for f, pv, name, prefix in includes:
        c = child_file(f, name)
        if c:
            parents.setdefault(c, []).append(((f, pv), prefix))

    def prefixes(node, seen=()):
        """Every full prefix a router is mounted at, and whether the chain reaches a FastAPI app."""
        own = routers.get(node, {}).get("prefix", "")
        if node in roots:
            return [(own, True)]
        out = []
        for par, inc in parents.get(node, []):
            if par in seen:
                continue
            for pp, ok in prefixes(par, seen + (node,)):
                out.append((pp + inc + own, ok))
        return out or [(own, False)]

    res = []
    for f, var, method, path, line in decs:
        for pre, reached in prefixes((f, var)):
            full = ("/" + (pre + path).strip("/")) if (pre + path).strip("/") else "/"
            res.append(_rec(repo, "server", full, rel[f], line, method=method.upper(), symbol="%s.%s" % (rel[f], var), resolved=reached,
                            **({} if reached else {"unresolved": "the router is not reached from a FastAPI app, so the mount prefix is unknown"})))
    return res


# ---------------------------------------------------------------- .NET
def net_routes(repo: str, root: Path) -> list:
    res = []
    flist = list(_files(root, (".cs",)))
    texts = _texts(root, flist)
    for f in flist:
        t = texts[str(f)]
        if "Controller" not in t and ".Map" not in t:
            continue
        rel = str(f)
        lines = t.splitlines()
        cls_routes, cls_name, pending = [], "", []
        for i, ln in enumerate(lines, 1):
            s = ln.strip()
            if s.startswith("["):
                pending.append((i, s))
                continue
            cm = re.search(r"\bclass\s+(\w+)", s)
            if cm and not s.startswith("//"):
                cls_name = cm.group(1)
                cls_routes = [re.search(r"\[Route\(\"([^\"]*)\"", a).group(1) for _, a in pending if re.search(r"\[Route\(\"([^\"]*)\"", a)]
                pending = []
                continue
            if pending:
                sig = re.search(r"\b(\w+)\s*\(", s)
                acts = []
                for ai, a in pending:
                    hm = re.match(r"\[Http(Get|Post|Put|Delete|Patch)(?:\(\s*\"([^\"]*)\")?", a)
                    if hm:
                        acts.append((ai, hm.group(1).upper(), hm.group(2) or ""))
                rt = [re.search(r"\[Route\(\"([^\"]*)\"", a).group(1) for _, a in pending if re.search(r"\[Route\(\"([^\"]*)\"", a)]
                for ai, method, tmpl in acts:
                    tmpl = tmpl or (rt[0] if rt else "")
                    base = cls_routes or [""]
                    for b in base:
                        full = tmpl.lstrip("~/") if tmpl.startswith(("~/", "/")) else "/".join(x for x in (b, tmpl) if x)
                        full = full.replace("[controller]", re.sub(r"Controller$", "", cls_name))
                        res.append(_rec(repo, "server", "/" + full.strip("/"), rel, ai, method=method, symbol="%s.%s" % (cls_name, sig.group(1) if sig else "?")))
                pending = []
            for mm in re.finditer(r"\.Map(Get|Post|Put|Delete|Patch)\(\s*\"([^\"]*)\"", ln):
                res.append(_rec(repo, "server", "/" + mm.group(2).strip("/"), rel, i, method=mm.group(1).upper(), symbol="minimal-api"))
    return res


def net_consts(repo: str, root: Path) -> tuple:
    """Route constants (name, resolved path) and every place a qualified constant name is used."""
    consts, uses = [], []
    names = []
    cs_files = list(_files(root, (".cs",)))
    cs_texts = _texts(root, cs_files)
    for f in cs_files:
        t = cs_texts[str(f)]
        if "static class" not in t:
            continue
        rel = str(f)
        top = {m.group(1): m.group(2) for m in re.finditer(r"\bconst\s+string\s+(\w+)\s*=\s*\"([^\"]*)\"", t)}
        stack = []  # (indent, class name)
        for i, ln in enumerate(t.splitlines(), 1):
            cm = re.match(r"(\s*)(?:public\s+)?static\s+class\s+(\w+)", ln)
            if cm:
                ind = len(cm.group(1))
                while stack and stack[-1][0] >= ind:
                    stack.pop()
                stack.append((ind, cm.group(2)))
                continue
            vm = re.search(r"(?:const\s+string\s+(\w+)\s*=|static\s+string\s+(\w+)\s*\([^)]*\)\s*=>)\s*(\$?)\"([^\"]*)\"", ln)
            if vm and stack:
                name = vm.group(1) or vm.group(2)
                val = vm.group(4)
                if vm.group(3):
                    val = re.sub(r"\{(\w+)\}", lambda m: top.get(m.group(1), m.group(0)), val)
                if re.match(r"/?[\w-]+/[\w/{}.-]+", val):
                    sym = ".".join([c for _, c in stack] + [name])
                    consts.append(_rec(repo, "const", val, rel, i, symbol=sym))
                    names.append(sym)
    if names:
        roots = {n.split(".")[0] for n in names}
        rx = re.compile(r"\b(" + "|".join(map(re.escape, sorted(roots))) + r")((?:\.\w+)+)")
        known = set(names)
        for f in cs_files:
            t = cs_texts[str(f)]
            if not any(r in t for r in roots):
                continue
            rel = str(f)
            for i, ln in enumerate(t.splitlines(), 1):
                for m in rx.finditer(ln):
                    sym = m.group(1) + m.group(2)
                    if sym in known:
                        uses.append(_rec(repo, "use", "", rel, i, symbol=sym))
    return consts, uses


# ---------------------------------------------------------------- Angular
def fe_calls(repo: str, root: Path) -> list:
    res = []
    call = re.compile(r"\b(\w*)\.(get|post|put|delete|patch)(?:<[^>(]*(?:<[^>]*>)?[^>(]*>)?\(\s*", re.I)
    ts_files = list(_files(root, (".ts",), only=("apps", "libs")))
    ts_texts = _texts(root, ts_files)
    for f in ts_files:
        t = ts_texts[str(f)]
        if not re.search(r"\.(get|post|put|delete|patch)\b", t):
            continue
        rel = str(f)
        strs = {}  # NAME -> '/x'; NAME.KEY -> '/x'
        for m in re.finditer(r"(?:const|readonly|private readonly|static readonly)\s+(\w+)(?:\s*:\s*[^=]+)?\s*=\s*(['\"`])([^'\"`]*)\2", t):
            strs[m.group(1)] = m.group(3)
        for m in re.finditer(r"(?:const|readonly|static readonly)\s+(\w+)(?:\s*:\s*[^=]+)?\s*=\s*\{([^}]*)\}", t):
            for k in re.finditer(r"(\w+)\s*:\s*(['\"`])([^'\"`]*)\2", m.group(2)):
                strs["%s.%s" % (m.group(1), k.group(1))] = k.group(3)

        def resolve(expr):
            e = expr.strip()
            lit = re.match(r"(['\"`])(.*?)\1", e, re.S)
            if lit:
                v = lit.group(2)
                v = re.sub(r"\$\{\s*(?:this\.)?([\w.]+)\s*\}", lambda m: strs.get(m.group(1), "{}") if m.group(1) in strs else "{}", v)
                return v
            ident = re.match(r"(?:this\.)?([\w.]+)", e)
            if ident and ident.group(1) in strs:
                return strs[ident.group(1)]
            return None

        for m in call.finditer(t):
            recv, method = m.group(1), m.group(2).lower()
            tail = t[m.end():m.end() + 300]
            first = re.match(r"(`[^`]*`|'[^']*'|\"[^\"]*\"|[\w.$]+)", tail)
            if not first:
                continue
            path = resolve(first.group(1))
            looks_http = bool(re.search(r"http|data|api|client|rest|service", recv, re.I))
            if path is None:
                if looks_http and not first.group(1).startswith(("'", '"', "`")) and re.search(r"http|data", recv, re.I):
                    res.append(_rec(repo, "client", "", rel, _line(t, m.start()), method=method.upper(), unresolved="URL comes from `%s`, which was not resolved" % first.group(1)[:60]))
                continue
            if not (looks_http or path.startswith("/")) or "/" not in path:
                continue
            res.append(_rec(repo, "client", path, rel, _line(t, m.start()), method=method.upper()))
    return res


# ---------------------------------------------------------------- index and chains
def build(repos: dict) -> dict:
    """repos: name -> a Tree (a repo read through git at origin/main) or a path (a plain folder). The kind of each repo is read from its contents."""
    recs = []
    shown = {}
    for name, p in repos.items():
        root = gitref.as_tree(p)
        shown[name] = root.root + ("@" + root.ref if root.ref else "")
        if not Path(root.root).is_dir():
            continue
        if any(x.endswith(".csproj") for x in root.paths()) or root.is_dir("trunk"):
            recs += net_routes(name, root)
            c, u = net_consts(name, root)
            recs += c + u
        elif root.exists("angular.json") or root.exists("nx.json") or root.is_dir("apps"):
            recs += fe_calls(name, root)
        else:
            recs += py_routes(name, root)
    return {"version": 1, "repos": shown, "records": recs, "stats": stats(recs)}


def stats(recs: list) -> dict:
    out = {}
    for r in recs:
        k = "%s:%s" % (r["repo"], r["kind"])
        out[k] = out.get(k, 0) + 1
        if r.get("unresolved"):
            out[k + ":unresolved"] = out.get(k + ":unresolved", 0) + 1
    return out


def _suffix_match(a: str, b: str) -> bool:
    """Equal, or one ends with the other on a segment boundary (and at least two segments agree)."""
    if not a or not b:
        return False
    if a == b:
        return True
    long, short = (a, b) if len(a) >= len(b) else (b, a)
    return long.endswith("/" + short) and short.count("/") >= 1


def chains(index: dict, query: str, limit: int = 12) -> list:
    """Chains FE call -> .NET action -> (same-file use of a route constant) -> Python route, found by path."""
    q = query.lower().strip("/")
    recs = index["records"]
    servers = [r for r in recs if r["kind"] == "server"]
    net = [r for r in servers if r["file"].endswith(".cs")]
    py = [r for r in servers if r["file"].endswith(".py")]
    clients = [r for r in recs if r["kind"] == "client" and r["norm"]]
    consts = [r for r in recs if r["kind"] == "const"]
    uses = [r for r in recs if r["kind"] == "use"]
    out = []
    seeds = [r for r in recs if r["kind"] in ("server", "const", "client") and (q in r["norm"] or q in (r.get("symbol") or "").lower())]
    for s in seeds:
        hops = {"seed": s}
        if s["kind"] == "client":
            hops["client"] = s
        elif s["kind"] == "const":
            hops["const"] = s
        elif s["file"].endswith(".cs"):
            hops["net"] = s
        else:
            hops["py"] = s
        key = None
        if "py" in hops:
            for c in consts:
                if _suffix_match(strip_gateway(c["norm"]), strip_gateway(s["norm"])):
                    hops["const"] = c
                    break
        if "const" in hops:
            for p in py:
                if "py" not in hops and _suffix_match(strip_gateway(hops["const"]["norm"]), strip_gateway(p["norm"])):
                    hops["py"] = p
            hops["uses"] = [u for u in uses if u["symbol"] == hops["const"]["symbol"]][:4]
            if "net" not in hops:
                for u in hops["uses"]:
                    cand = [n for n in net if n["file"] == u["file"] and n["line"] <= u["line"]]
                    if cand:
                        hops["net"] = max(cand, key=lambda n: n["line"])
                        hops["net_link"] = "the constant is used in the same file, below this action (proximity, not proof)"
                        break
                    stem = re.sub(r"(Orchestrator|Service|Client|Helper|Manager)$", "", Path(u["file"]).stem)
                    byname = [n for n in net if stem and Path(n["file"]).stem == stem + "Controller"]
                    if byname:
                        hops["net"] = byname[0]
                        hops["net_link"] = "%s uses the constant (%s:%s); %s is the controller with the same name stem (a naming guess, not a call graph)" % (
                            Path(u["file"]).name, u["file"], u["line"], Path(byname[0]["file"]).name)
                        break
        if "net" in hops:
            hops["clients"] = [c for c in clients if _suffix_match(c["norm"], hops["net"]["norm"])][:4]
            if "client" in hops:
                hops["clients"] = [hops["client"]]
        if len([k for k in ("clients", "net", "const", "py") if hops.get(k)]) >= 2 or q:
            key = tuple(sorted((k, v["file"], v["line"]) for k, v in hops.items() if isinstance(v, dict) and k != "seed"))
            if key and key not in [o["_k"] for o in out]:
                hops["_k"] = key
                out.append(hops)
        if len(out) >= limit:
            break
    return out


def render(chs: list) -> str:
    if not chs:
        return "no route matches"
    lines = []
    for n, c in enumerate(chs, 1):
        lines.append("chain %d" % n)
        for label, key in (("UI call", "clients"), ("API action", "net"), ("route constant", "const"), ("Python route", "py")):
            v = c.get(key)
            for x in (v if isinstance(v, list) else ([v] if v else [])):
                lines.append("  %-14s %s %s   %s:%s  [%s]" % (label, x.get("method", ""), x["path"] or "(unresolved)", x["file"], x["line"], x["repo"]))
        if c.get("uses"):
            lines.append("  constant used  " + ", ".join("%s:%s" % (u["file"], u["line"]) for u in c["uses"]))
        if c.get("net_link"):
            lines.append("  note: " + c["net_link"])
        for k in ("py", "net"):
            if c.get(k) and c[k].get("unresolved"):
                lines.append("  warning (%s): %s" % (k, c[k]["unresolved"]))
    return "\n".join(lines)


def render_payloads(chs: list, repos: dict, terms: list) -> str:
    """Under each chain with a .NET use of the route constant and a Python route: the fields the .NET type sends against the Python request model."""
    import contract
    paths = {k.split("@")[0]: v for k, v in repos.items()}
    out = []
    for n, c in enumerate(chs, 1):
        use, py = (c.get("uses") or [None])[0], c.get("py")
        if not use or not py or not use["file"].endswith(".cs") or use["repo"] not in paths or py["repo"] not in paths:
            continue
        try:
            rep = contract.payload_report(paths[use["repo"]], use["file"], use["line"], paths[py["repo"]], py["file"], py["line"], terms)
        except (OSError, ValueError) as e:
            rep = {"note": "payload comparison failed: %s" % e}
        out.append("chain %d payload\n%s" % (n, contract.render_report(rep)))
    return "\n".join(out)


def main(a: list, find_repos) -> int:
    def arg(flag, default=None):
        return a[a.index(flag) + 1] if flag in a and a.index(flag) + 1 < len(a) else default

    def repos_to_read() -> dict:
        """--repo NAME=PATH reads that folder as it is; otherwise the person's clones, each read at the fetched origin/main through git (no checkout folder)."""
        given = dict(x.split("=", 1) for i, x in enumerate(a) if i and a[i - 1] == "--repo" and "=" in x)
        return given or {n: gitref.Tree(p, fetch="--no-fetch" not in a) for n, p in find_repos().items()}

    sub = a[1] if len(a) > 1 else ""
    if sub == "routes":
        repos = repos_to_read()
        idx = build(repos)
        out = arg("--out")
        if out:
            Path(out).write_text(json.dumps(idx, indent=1))
        print(json.dumps(idx["stats"], indent=1))
        return 0
    if sub == "find" and len(a) > 2:
        f = arg("--index")
        repos = repos_to_read()
        idx = json.loads(Path(f).read_text()) if f else build(repos)
        chs = chains(idx, a[2])
        print(render(chs))
        if "--no-payload" not in a:
            print(render_payloads(chs, repos, [t for t in (arg("--terms") or "").split(",") if t]))
        return 0
    print("usage: shipwright trace routes|find ...", file=sys.stderr)
    return 1
