"""Behavior of the shell-command parsing the agent hooks decide on.

Spec: tests/specs/lane-misfires.txt
"""

import importlib.util
from pathlib import Path
import sys

_TREE_ROOT = Path(__file__).resolve().parents[2]
_HOOKS_DIR = _TREE_ROOT / ".claude" / "hooks"


def _load_hook(filename, module_name):
    if str(_HOOKS_DIR) not in sys.path:
        sys.path.insert(0, str(_HOOKS_DIR))
    spec = importlib.util.spec_from_file_location(module_name, _HOOKS_DIR / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def _refused_by_lane(module, commands):
    payload = {"cwd": str(_TREE_ROOT)}
    return {c for c in commands if module.verdict("Bash", {"command": c}, payload) is not None}


def _refused_by_md(module, commands):
    return {c for c in commands if module.verdict(c, module.ROOT) is not None}


def _free_subset(module, commands):
    return {c for c in commands if module.is_free_bash(c)}


def test_a_command_joined_by_a_newline_keeps_its_own_verdict_under_a_commit():
    lane = _load_hook("tests-lane.py", "lane_misfires_tests_lane")
    seconds = [
        "sed -i 's/a/b/' tests/t.py",
        "echo x > tests/t.py",
        "cat tests/t.py",
        "venv/bin/pytest tests/t.py -q",
    ]
    joined = {c: 'git commit -m "it\'s here"\n' + c for c in seconds}
    in_message = {c: 'git commit -m "note\n' + c + '"' for c in seconds}
    refused = _refused_by_lane(lane, [*joined.values(), *in_message.values()])
    assert refused == {joined["sed -i 's/a/b/' tests/t.py"], joined["echo x > tests/t.py"]}


def test_a_quoted_substitution_is_judged_by_the_command_it_would_run():
    md = _load_hook("md-by-tool.py", "lane_misfires_md_by_tool")
    inner = [
        "cp scratch.md docs/plan.md",
        "printf y > docs/new.md",
        "ls /tmp",
        "wc -l /tmp/notes.txt",
    ]
    bare = {i: "echo hi $(" + i + ")" for i in inner}
    double_quoted = {i: 'echo hi "$(' + i + ')"' for i in inner}
    single_quoted = {i: "echo hi '$(" + i + ")'" for i in inner}
    commands = [*bare.values(), *double_quoted.values(), *single_quoted.values()]
    refused = _refused_by_md(md, commands)
    writes = ("cp scratch.md docs/plan.md", "printf y > docs/new.md")
    assert refused == {bare[w] for w in writes} | {double_quoted[w] for w in writes}


def test_a_backslash_escaped_quote_opens_no_heredoc():
    md = _load_hook("md-by-tool.py", "lane_misfires_md_by_tool")
    seconds = [
        "cp scratch.md docs/plan.md",
        "printf y > docs/new.md",
        "wc -l CLAUDE.md",
        "ls /tmp",
    ]
    after_escape = {c: 'echo "a \\" <<EOF b"\n' + c for c in seconds}
    real_heredoc = "cat <<EOF\ncp scratch.md docs/plan.md\nEOF"
    refused = _refused_by_md(md, [*after_escape.values(), real_heredoc])
    assert refused == {
        after_escape["cp scratch.md docs/plan.md"],
        after_escape["printf y > docs/new.md"],
    }


def test_a_newline_inside_a_quoted_span_is_data_not_a_second_command():
    free_bash = _load_hook("free_bash.py", "lane_misfires_free_bash")
    seconds = [
        "sed -n '1,5p' x",
        "wc -l CLAUDE.md",
        "rm -rf /tmp/y",
        "echo hi $(ls)",
    ]
    quoted = {c: 'cd "/tmp/x\n' + c + '"' for c in seconds}
    unquoted_join = "cd /tmp/x\nrm -rf /tmp/y"
    free = _free_subset(free_bash, [*quoted.values(), unquoted_join])
    assert free == {quoted["sed -n '1,5p' x"], quoted["wc -l CLAUDE.md"], quoted["rm -rf /tmp/y"]}
