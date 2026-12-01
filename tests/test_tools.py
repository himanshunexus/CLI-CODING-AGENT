import pytest

from agentcli.tools import ToolError, default_registry
from agentcli.tools.base import ToolContext

REG = default_registry()


def run(name, ctx, **args):
    return REG.get(name).execute(args, ctx)


def test_write_then_read(ctx):
    assert "Created" in run("write_file", ctx, path="a/b.txt", content="one\ntwo\nthree\n")
    out = run("read_file", ctx, path="a/b.txt")
    assert "one" in out and "three" in out and "1\t" in out


def test_read_offset_limit(ctx):
    run("write_file", ctx, path="f.txt", content="\n".join(f"line{i}" for i in range(1, 11)))
    out = run("read_file", ctx, path="f.txt", offset=3, limit=2)
    assert "line3" in out and "line4" in out and "line5" not in out and "offset=5" in out


def test_path_escape_blocked(ctx):
    with pytest.raises(ToolError):
        run("read_file", ctx, path="../secret.txt")
    with pytest.raises(ToolError):
        run("write_file", ctx, path="/etc/evil", content="x")


def test_read_missing_and_binary(ctx):
    with pytest.raises(ToolError):
        run("read_file", ctx, path="nope.txt")
    (ctx.workdir / "bin.dat").write_bytes(b"\x00\x01\x02")
    with pytest.raises(ToolError):
        run("read_file", ctx, path="bin.dat")


def test_edit_file(ctx):
    run("write_file", ctx, path="x.py", content="a = 1\nb = 2\n")
    run("edit_file", ctx, path="x.py", old_str="b = 2", new_str="b = 3")
    assert (ctx.workdir / "x.py").read_text() == "a = 1\nb = 3\n"


def test_edit_requires_unique_match(ctx):
    run("write_file", ctx, path="x.py", content="x = 1\nx = 1\n")
    with pytest.raises(ToolError, match="2 times"):
        run("edit_file", ctx, path="x.py", old_str="x = 1", new_str="x = 2")
    with pytest.raises(ToolError, match="not found"):
        run("edit_file", ctx, path="x.py", old_str="zzz", new_str="y")


def test_list_dir(ctx):
    (ctx.workdir / "sub").mkdir()
    (ctx.workdir / "file.txt").write_text("hi")
    out = run("list_dir", ctx)
    assert "sub/" in out and "file.txt" in out


def test_grep(ctx):
    run("write_file", ctx, path="src/m.py", content="def hello():\n    return 1\n")
    run("write_file", ctx, path=".git/ignored.py", content="def hello(): pass\n")
    out = run("grep", ctx, pattern=r"def \w+")
    assert "src/m.py:1" in out and ".git" not in out
    assert run("grep", ctx, pattern="nomatch") == "No matches."
    with pytest.raises(ToolError):
        run("grep", ctx, pattern="(")


def test_bash_runs_in_workdir(ctx):
    out = run("bash", ctx, command="echo hi && pwd")
    assert "exit code: 0" in out and "hi" in out and str(ctx.workdir) in out


def test_bash_nonzero_exit_reported(ctx):
    assert "exit code: 3" in run("bash", ctx, command="exit 3")


def test_bash_timeout(ctx):
    with pytest.raises(ToolError, match="timed out"):
        run("bash", ctx, command="sleep 5", timeout=1)


@pytest.mark.parametrize("cmd", ["rm -rf /", "rm -rf ~", "sudo shutdown now", ":(){ :|:& };:", "mkfs.ext4 /dev/sda1"])
def test_bash_blocks_dangerous(ctx, cmd):
    with pytest.raises(ToolError, match="Refused"):
        run("bash", ctx, command=cmd)


def test_bash_allows_normal_rm(ctx):
    (ctx.workdir / "junk").mkdir()
    assert "exit code: 0" in run("bash", ctx, command="rm -rf junk")


def test_bad_args_give_helpful_error(ctx):
    with pytest.raises(ToolError, match="Invalid arguments"):
        run("read_file", ctx)  # missing path


def test_output_truncation(ctx):
    out = run("bash", ctx, command="python3 -c \"print('x' * 10000)\"")
    assert "truncated" in out and len(out) < 2600


def test_declarations_are_clean_json_schema():
    for decl in REG.declarations():
        params = decl["parameters"]
        assert params["type"] == "object"
        assert "title" not in params
        for prop in params["properties"].values():
            assert "title" not in prop and "default" not in prop
            assert "description" in prop
