"""Checks (without network) that our tool schemas are accepted by the real SDK types."""
from google.genai import types

from agentcli.llm import build_tools
from agentcli.tools import default_registry


def test_declarations_build_into_sdk_types():
    tools = build_tools(default_registry().declarations())
    decls = tools[0].function_declarations
    assert {d.name for d in decls} == {"read_file", "list_dir", "grep", "write_file", "edit_file", "bash"}
    for d in decls:
        assert d.parameters.type == types.Type.OBJECT
        assert d.parameters.properties


def test_required_fields_marked():
    decls = {d.name: d for d in build_tools(default_registry().declarations())[0].function_declarations}
    assert decls["write_file"].parameters.required == ["path", "content"]
    assert decls["bash"].parameters.required == ["command"]
    assert not decls["list_dir"].parameters.required


def test_generate_config_builds():
    types.GenerateContentConfig(
        system_instruction="x",
        tools=build_tools(default_registry().declarations()),
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )
