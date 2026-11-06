import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "shipwright" / "scripts"))
import routemap as rm  # noqa: E402


def test_norm_makes_parameters_comparable():
    assert rm.norm("/Api/Ask/{id}/x?y=1") == "api/ask/{}/x"
    assert rm.norm("/a/${this.base}/b/:id") == "a/{}/b/{}"
    assert rm.norm("a//b/") == "a/b"
    assert rm.strip_gateway("dgcb/api/x") == "api/x" and rm.strip_gateway("api/x") == "api/x"


def test_suffix_match_needs_a_segment_boundary_and_two_segments():
    assert rm._suffix_match("api/ask/orchestrator/connect", "ask/orchestrator/connect")
    assert not rm._suffix_match("api/xask/connect", "ask/connect")  # not on a segment boundary
    assert not rm._suffix_match("api/connect", "connect")  # one segment is too weak
    assert not rm._suffix_match("", "a/b")


def write(root, rel, text):
    f = root / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)


def test_python_prefix_chain_and_a_decorator_line(tmp_path):
    write(tmp_path, "backend/app/server.py", "from fastapi import FastAPI\nfrom app.api import api_router\napp = FastAPI(root_path='/svc')\napp.include_router(api_router, prefix='/api')\n")
    write(tmp_path, "backend/app/api/__init__.py", "from fastapi import APIRouter\nfrom ask.o import router as r\napi_router = APIRouter()\napi_router.include_router(r, prefix='/ask')\n")
    write(tmp_path, "backend/ask/o.py", "from fastapi import APIRouter\nrouter = APIRouter(prefix='/v1/o')\n\n\n@router.get('/{id}')\nasync def g(id):\n    pass\n")
    recs = rm.py_routes("py", tmp_path)
    assert [(r["method"], r["path"], r["line"], r["resolved"]) for r in recs] == [("GET", "/api/ask/v1/o/{id}", 5, True)]


def test_python_loop_over_a_tuple_of_routers_mounts_each_at_every_prefix(tmp_path):
    write(tmp_path, "backend/app.py", "from fastapi import FastAPI\nfrom backend.m import router as a_router\nfrom backend.n import router as b_router\n"
                                      "def make():\n    app = FastAPI()\n    ROUTERS = (a_router, b_router)\n    for r in ROUTERS:\n        app.include_router(r, prefix='/dg')\n        app.include_router(r, prefix='/dg/v1')\n")
    write(tmp_path, "backend/m.py", "from fastapi import APIRouter\nrouter = APIRouter()\n\n\n@router.post('/chat')\nasync def c():\n    pass\n")
    write(tmp_path, "backend/n.py", "from fastapi import APIRouter\nrouter = APIRouter()\n\n\n@router.get('/files')\nasync def f():\n    pass\n")
    got = sorted((r["path"], r["resolved"]) for r in rm.py_routes("py", tmp_path))
    assert got == [("/dg/chat", True), ("/dg/files", True), ("/dg/v1/chat", True), ("/dg/v1/files", True)]


def test_python_router_that_no_app_mounts_is_flagged_not_guessed(tmp_path):
    write(tmp_path, "backend/x.py", "from fastapi import APIRouter\nrouter = APIRouter(prefix='/only')\n\n\n@router.get('/a')\nasync def a():\n    pass\n")
    (r,) = rm.py_routes("py", tmp_path)
    assert r["resolved"] is False and "not reached" in r["unresolved"]


def test_dotnet_attribute_routes_combine_and_expand_controller(tmp_path):
    write(tmp_path, "trunk/W/C/SkillController.cs", '[ApiController]\n[Route("api/[controller]")]\npublic class SkillController : ControllerBase\n{\n'
                                                      '    [HttpGet("{id:long}")]\n    public IActionResult G(long id) => Ok();\n\n    [HttpPost("~/absolute/path")]\n    public IActionResult P() => Ok();\n}\n')
    got = {(r["method"], r["path"]) for r in rm.net_routes("net", tmp_path)}
    assert got == {("GET", "/api/Skill/{id:long}"), ("POST", "/absolute/path")}


def test_dotnet_constants_resolve_the_prefix_and_find_uses(tmp_path):
    write(tmp_path, "trunk/C/R.cs", 'public static class R\n{\n    public const string Prefix = "/dgcb";\n    public static class S\n    {\n'
                                    '        public const string A = $"{Prefix}/api/s/a";\n        public static string B(string id) => $"{Prefix}/api/s/b/{id}";\n    }\n}\n')
    write(tmp_path, "trunk/C/U.cs", "class U { void M() { Send(R.S.A); Send(R.S.B(x)); } }\n")
    consts, uses = rm.net_consts("net", tmp_path)
    assert {(c["symbol"], c["norm"]) for c in consts} == {("R.S.A", "dgcb/api/s/a"), ("R.S.B", "dgcb/api/s/b/{}")}
    assert {u["symbol"] for u in uses} == {"R.S.A", "R.S.B"}


def test_angular_calls_resolve_constants_and_flag_the_rest(tmp_path):
    write(tmp_path, "apps/lxp/src/a.service.ts",
          "const API = { CRUD: '/maestro/quiz' };\nexport class A {\n  private readonly baseUrl = '/ask';\n  x() { return this.http.post(API.CRUD, {}); }\n"
          "  y() { return this.http.get(`${this.baseUrl}/status`); }\n  z(u: string) { return this.http.get(u); }\n}\n")
    recs = rm.fe_calls("fe", tmp_path)
    ok = {(r["method"], r["path"]) for r in recs if r["path"]}
    assert ok == {("POST", "/maestro/quiz"), ("GET", "/ask/status")}
    assert [r for r in recs if r.get("unresolved")] and all(r["path"] == "" for r in recs if r.get("unresolved"))


def test_skips_tests_and_build_output(tmp_path):
    write(tmp_path, "backend/tests/t.py", "from fastapi import APIRouter\nrouter = APIRouter()\n@router.get('/t')\ndef t():\n    pass\n")
    write(tmp_path, "backend/node_modules/x.py", "x = 1\n")
    assert rm.py_routes("py", tmp_path) == []


def test_chains_report_no_match_and_cli_usage(tmp_path):
    assert rm.render(rm.chains({"records": []}, "nothing")) == "no route matches"
    assert rm.main(["trace"], lambda: {}) == 1
