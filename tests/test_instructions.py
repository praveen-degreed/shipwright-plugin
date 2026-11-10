"""Keep the skills and agents true: every command, skill, agent and file they name must exist, and every file must say what it is for.
A drift guard: it would have caught the reference problems in the 2026-11-10 audit."""
import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "shipwright"
SKILLS = {p.parent.name: p for p in PLUGIN.glob("skills/*/SKILL.md")}
AGENTS = {p.stem: p for p in PLUGIN.glob("agents/*.md")}
CODE = "\n".join(p.read_text() for p in list(PLUGIN.glob("scripts/*.py")) + list(PLUGIN.glob("driver/*.py")))
# names used as markers or examples, not as skills or agents
NOT_REFS = {"evidence"}
# paths that live in a product repo or are examples, not in this plugin
REPO_SIDE = ("trunk", "backend", "apps", "kb/", ".claude/", "docs/", ".shipwright", "~", "$", "<", "playbooks/", "frontend")
FILES = {**{"skill:" + k: v for k, v in SKILLS.items()}, **{"agent:" + k: v for k, v in AGENTS.items()}}


def _front(text):
    m = re.match(r"---\n(.*?)\n---", text, re.S)
    return m.group(1) if m else ""


def test_there_are_files_to_check():
    assert len(SKILLS) >= 20 and len(AGENTS) >= 15


def test_every_file_has_a_name_that_matches_and_a_description_that_says_the_job():
    for key, p in FILES.items():
        fm = _front(p.read_text())
        name = re.search(r"^name:\s*(\S+)", fm, re.M)
        desc = re.search(r"^description:\s*(.+)", fm, re.M)
        assert name and name.group(1) == key.split(":")[1], (key, "name must match the folder or file")
        assert desc and len(desc.group(1)) >= 40, (key, "description must say what it is for and when to use it")


def test_shipwright_commands_named_in_instructions_exist_in_the_code():
    for key, p in FILES.items():
        for m in set(re.findall(r"`shipwright ([a-z][\w-]*)(?: ([a-z][\w-]*))?", p.read_text())):
            first, sub = m
            assert ('"%s"' % first) in CODE or ("'%s'" % first) in CODE or (" %s" % first) in CODE, (key, "unknown command: shipwright %s" % first)
            if first == "task" and sub and not sub.startswith("-") and sub.isalpha() or (first == "task" and "-" in sub):
                assert ('"%s"' % sub) in CODE or (" %s " % sub) in CODE or ("|%s|" % sub) in CODE or ("|%s" % sub) in CODE, (key, "unknown task subcommand: %s" % sub)


def test_skills_and_agents_named_with_the_plugin_prefix_exist():
    for key, p in FILES.items():
        for m in set(re.findall(r"shipwright:([a-z][\w-]*)", p.read_text())):
            if m in NOT_REFS:
                continue
            assert m in SKILLS or m in AGENTS, (key, "no skill or agent named shipwright:%s" % m)


def test_files_named_in_backticks_exist_in_the_plugin():
    for key, p in FILES.items():
        for m in set(re.findall(r"`((?:[\w.-]+/)+[\w.-]+\.(?:md|json|py|sh))`", p.read_text())):
            if m.startswith(REPO_SIDE) or "*" in m or "<" in m:
                continue
            cands = [p.parent / m, PLUGIN / m, PLUGIN / "scripts" / m, PLUGIN / "knowledge" / m, p.parent / ".." / ".." / m]
            assert any(c.exists() for c in cands), (key, "file not found: %s" % m)


def test_an_agent_that_cannot_write_but_must_save_output_says_how():
    for a in ("rca", "claim-verifier", "repo-mapper", "researcher", "design-verifier", "api-verifier"):
        text = AGENTS[a].read_text()
        assert "disallowedTools" in _front(text) and "permitted write" in text, (a, "say that the output file is written with a Bash redirect")


def test_the_read_only_flows_never_tell_the_model_to_implement_or_publish():
    inv = SKILLS["investigate"].read_text()
    assert "Read-only" in inv and "change no repo file" in inv
    for key in ("skill:investigate", "skill:learn"):
        text = FILES[key].read_text().lower()
        for bad in ("git push", "gh pr create", "gh pr merge"):
            assert bad not in text, (key, bad)


def test_the_change_proposal_reference_exists_and_is_pointed_to():
    ref = SKILLS["investigate"].parent / "change-proposal.md"
    assert ref.is_file() and "available" in ref.read_text() and "dependencies" in ref.read_text()
    assert "skills/investigate/change-proposal.md" in SKILLS["investigate"].read_text()


def test_every_plugin_root_path_named_in_an_instruction_exists():
    for key, p in FILES.items():
        for m in set(re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+\.(?:md|json|py|sh))", p.read_text())):
            assert (PLUGIN / m).exists(), (key, "path under the plugin root not found: %s" % m)


def test_the_readme_only_points_at_files_that_exist():
    root = PLUGIN.parent.parent
    text = (root / "README.md").read_text()
    for m in set(re.findall(r"`((?:[\w.-]+/)+[\w.-]+\.(?:md|json|py|html|yaml))`", text)):
        if m.startswith((".shipwright", "~", "$")) or "<" in m:        # runtime paths (a worktree's task file, the user's home), not repo files
            continue
        assert (root / m).exists(), "README names a file that does not exist: %s" % m
    for m in set(re.findall(r"`(docs/[\w./-]+/)`", text)):
        assert (root / m).is_dir(), m
    assert "20 skills" in text and "15 agents" in text and len(SKILLS) == 20 and len(AGENTS) == 15     # counts in the README stay true


def test_agents_that_query_datadog_list_only_its_read_tools_and_can_load_them():
    spec = __import__("importlib.util").util.spec_from_file_location("drv", PLUGIN / "driver" / "swdriver.py")
    drv = __import__("importlib.util").util.module_from_spec(spec)
    spec.loader.exec_module(drv)
    allowed = set(drv.DATADOG_READ_TOOLS.split(","))
    for a in ("chief", "rca"):
        line = re.search(r"^tools:\s*(.+)$", AGENTS[a].read_text(), re.M).group(1)
        names = [x.strip() for x in line.split(",")]
        dd = {x for x in names if x.startswith("mcp__plugin_datadog_mcp__")}
        assert dd == allowed, (a, "its Datadog tools must be exactly the read-only list in the driver")
        assert "ToolSearch" in names, (a, "Datadog tools are deferred: an agent cannot load them without ToolSearch")


def test_no_hardcoded_home_paths_in_skills_and_agents():
    """A run must write under $SHIPWRIGHT_HOME, never the real ~/.shipwright (the line that explains the default is the one exception)."""
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent / "plugins" / "shipwright"
    bad = []
    for f in list((root / "skills").glob("*/SKILL.md")) + list((root / "agents").glob("*.md")):
        for n, line in enumerate(f.read_text().splitlines(), 1):
            if "~/.shipwright" in line and "SHIPWRIGHT_HOME" not in line:
                bad.append("%s:%d" % (f.name, n))
    assert not bad, bad


def test_agents_told_to_load_a_layer_skill_can_load_it():
    """An agent without the Skill tool cannot load a skill: the layer skills were never reached until implementer and test-author had it."""
    import pathlib
    base = pathlib.Path(__file__).resolve().parent.parent / "plugins" / "shipwright" / "agents"
    for n in ("implementer", "test-author"):
        tools = [l for l in (base / (n + ".md")).read_text().splitlines() if l.startswith("tools:")][0]
        assert "Skill" in tools, n
