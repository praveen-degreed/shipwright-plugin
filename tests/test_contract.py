import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "shipwright" / "scripts"))
import contract  # noqa: E402


def _repo(root: Path, files: dict):
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)


NET = {
    "Orch.cs": """
public class Orch {
    private async Task<string> Send(Params parameters, string token = null)
    {
        string url = _base + Routes.Thing;
        return await _http.SendAsync<string>(HttpMethod.Post, url, parameters, token);
    }
}
""",
    "Models.cs": """
public class Params { public ThingDto Thing { get; set; } public long OrganizationId { get; set; } }
public class ThingDto : BaseDto { public string Title { get; set; } public string SourceLanguage { get; set; } public List<ItemDto> Items { get; set; } }
public class BaseDto { public int Id { get; set; } }
public class ItemDto { public string Text { get; set; } public int Score { get; set; } }
""",
}
PY = {
    "api.py": '''
@router.post("/thing")
async def thing(request: ThingRequest, request_data: Request):
    pass
''',
    "models.py": '''
class Base(BaseModel):
    userProfileKey: int = Field(..., alias="UserProfileKey")

class Item(BaseModel):
    text: str = Field(..., alias="Text")

class Thing(BaseModel):
    id: int = Field(..., alias="Id")
    title: str = Field(..., alias="Title")
    items: List[Item] = Field(
        default_factory=list, alias="Items")

class ThingRequest(Base):
    thing: Thing = Field(..., alias="Thing")
    organizationId: int = Field(..., alias="OrganizationId")
''',
}


def test_fields_dropped_on_the_wire_are_listed_and_ranked_by_ticket_terms(tmp_path):
    net, py = tmp_path / "net", tmp_path / "py"
    _repo(net, NET)
    _repo(py, PY)
    rep = contract.payload_report(net, "Orch.cs", 5, py, "api.py", 1, terms=["language"])
    assert (rep["net_type"], rep["py_type"]) == ("Params", "ThingRequest")
    assert rep["net_only"][0] == "Thing.SourceLanguage"           # the ticket's word first
    assert "Thing.Items.Score" in rep["net_only"]                  # nested fields are followed
    assert "UserProfileKey" in rep["py_only"]                      # inherited Python field the .NET type never sends
    assert "Thing.Title" not in rep["net_only"] and "Thing.Id" not in rep["net_only"]   # base-class property matched
    assert "dropped on the wire" in contract.render_report(rep)


def test_unresolvable_types_are_reported_not_guessed(tmp_path):
    net, py = tmp_path / "net", tmp_path / "py"
    _repo(net, {"A.cs": "public class A { void M() { var x = 1; } }\n"})
    _repo(py, {"b.py": "def nothing():\n    pass\n"})
    rep = contract.payload_report(net, "A.cs", 1, py, "b.py", 1)
    assert rep["note"] and not rep["net_only"]
