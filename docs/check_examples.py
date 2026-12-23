#!/usr/bin/env python3
"""Compare the tables of the README and docs/ with the plugin source.

It reads the source as an AST and imports only the standard library.
"""
import ast
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ast.parse((ROOT / "ovos_PHAL_plugin_system/__init__.py").read_text())
FUNCTIONS = {n.name: n for n in ast.walk(SOURCE) if isinstance(n, ast.FunctionDef)}
failures = []


def show(value):
    """Render a Python default as the docs write it."""
    if value is None or value == "":
        return "not set"
    if isinstance(value, bool):
        return f"`{str(value).lower()}`"
    return f"`{value}`"


def compare(what, documented, actual):
    print(f"{what}: {len(actual)} in code, {len(documented)} in docs")
    if documented != actual:
        failures.append(f"{what}\n  docs: {documented}\n  code: {actual}")


def table(page, header):
    """Rows of the table that starts with `header`, keyed by the first cell."""
    lines = (ROOT / page).read_text().splitlines()
    rows = {}
    for line in lines[lines.index(header) + 2:]:
        if not line.startswith("|"):
            break
        cells = [c.strip() for c in line.strip("|").split("|")]
        rows[cells[0].strip("`")] = cells[1:]
    return rows


def calls(node, attribute):
    for call in ast.walk(node):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) \
                and call.func.attr == attribute:
            yield call


def data_reads(node):
    """`message.data` keys that a function reads, with their defaults."""
    reads = {}
    for call in calls(node, "get"):
        if ast.unparse(call.func.value) == "message.data":
            default = call.args[1].value if len(call.args) > 1 else None
            reads[call.args[0].value] = default
    for sub in ast.walk(node):
        if isinstance(sub, ast.Subscript) and ast.unparse(sub.value) == "message.data":
            reads.setdefault(sub.slice.value, None)
    return reads


def check_config_keys():
    fallbacks = {}
    for node in ast.walk(SOURCE):
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or) \
                and isinstance(node.values[-1], ast.Constant):
            for call in calls(node.values[0], "get"):
                fallbacks[id(call)] = node.values[-1].value
    actual = {}
    for call in calls(SOURCE, "get"):
        if ast.unparse(call.func.value) not in ("config", "self.config"):
            continue
        default = call.args[1].value if len(call.args) > 1 else fallbacks.get(id(call))
        actual[call.args[0].value] = show(default)
    documented = {k: v[0] for k, v in
                  table("README.md", "| Key | Default | Effect |").items()}
    compare("configuration keys", documented, actual)


def check_messages():
    handlers = {}
    for call in calls(SOURCE, "on"):
        topic, handler = call.args
        name = handler.attr if isinstance(handler, ast.Attribute) else handler.id
        handlers[topic.value] = name

    listens = table("docs/bus-messages.md",
                    "| Message | Data read, with default | What the plugin does |")
    compare("messages listened for", sorted(listens), sorted(handlers))

    documented, actual = {}, {}
    for topic, name in handlers.items():
        if topic == "system.factory.reset" or topic not in listens:
            continue
        reads = data_reads(FUNCTIONS[name])
        actual[topic] = ", ".join(
            f"`{k}`" if v is None else f"`{k}`: {show(v)}"
            for k, v in reads.items()) or "none"
        documented[topic] = listens[topic][0]
    compare("data keys of the messages", documented, actual)

    emitted = {c.args[0].value for c in calls(SOURCE, "forward")}
    emitted |= {c.args[0].value for c in ast.walk(SOURCE)
                if isinstance(c, ast.Call) and ast.unparse(c.func) == "Message"}
    emitted |= {f"{topic}.response" for topic, name in handlers.items()
                if any(calls(FUNCTIONS[name], "response"))}
    documented = table("docs/bus-messages.md", "| Message | Data | When |")
    compare("messages emitted", sorted(documented), sorted(emitted))


def check_factory_reset():
    handler = FUNCTIONS["handle_factory_reset_request"]
    actual = {k: show(v) for k, v in data_reads(handler).items() if k != "skill_id"}
    documented = {k: v[0] for k, v in
                  table("docs/factory-reset.md",
                        "| Data key | Default | Effect |").items()}
    compare("factory reset data keys", documented, actual)

    actual = {}
    for loop in ast.walk(handler):
        if isinstance(loop, ast.For) and isinstance(loop.iter, ast.List):
            store = next(c.func.id for c in ast.walk(loop)
                         if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
                         and c.func.id.startswith("Json"))
            actual[store] = [e.value for e in loop.iter.elts]
    documented = {k: re.findall(r"`([^`]+)`", v[0]) for k, v in
                  table("docs/factory-reset.md", "| Store type | Names |").items()}
    compare("database stores", documented, actual)


def check_entry_points():
    groups = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["entry-points"]
    actual = {group: (name, target.split(":")[1])
              for group, plugins in groups.items()
              for name, target in plugins.items()}
    rows = table("docs/configuration.md",
                 "| Run mode | Entry point group | Class | Service |")
    documented = {cells[0].strip("`"): ("ovos-PHAL-plugin-system", cells[1].strip("`"))
                  for cells in rows.values()}
    compare("entry points", documented, actual)


def check_json_blocks():
    pages = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
    blocks = [b for page in pages
              for b in re.findall(r"^```json\n(.*?)^```", page.read_text(), re.S | re.M)]
    for block in blocks:
        json.loads(block)
    print(f"json blocks: {len(blocks)} parsed")


def check_python_blocks():
    pages = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
    blocks = [b for page in pages
              for b in re.findall(r"^```python\n(.*?)^```", page.read_text(), re.S | re.M)]
    for block in blocks:
        ast.parse(block)
    print(f"python blocks: {len(blocks)} parsed, not run (they need a messagebus)")


check_config_keys()
check_messages()
check_factory_reset()
check_entry_points()
check_json_blocks()
check_python_blocks()
for failure in failures:
    print(f"FAIL {failure}")
print(f"differences: {len(failures)}")
sys.exit(1 if failures else 0)
