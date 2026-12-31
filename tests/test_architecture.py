"""Keep the client and server sides of the code apart."""

import ast
from pathlib import Path


SRC = Path(__file__).resolve().parents[1] / "src"
SERVER_SIDE = {"server", "rules", "model"}
CLIENT_SIDE = {"client", "ui", "master_fsm", "ui_fsm", "adventure_fsm", "combat_fsm"}
GRAPHICS = {"panda3d", "direct", "directguiextension"}

# Imports still allowed while these screens wait to move to requests.
# Remove entries as screens are converted; do not add new ones.
UNCONVERTED = {}


def _imports(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            yield node.module.split(".")[0]


def _modules():
    for path in SRC.rglob("*.py"):
        relative = path.relative_to(SRC)
        yield relative.as_posix(), Path(relative.parts[0]).stem, set(_imports(path))


def test_client_code_does_not_import_server_code():
    crossings = {
        name: imports & SERVER_SIDE
        for name, side, imports in _modules()
        if side in CLIENT_SIDE and imports & SERVER_SIDE
    }
    assert crossings == UNCONVERTED


def test_server_code_does_not_import_client_code():
    for name, side, imports in _modules():
        if side in SERVER_SIDE:
            assert not imports & (CLIENT_SIDE | GRAPHICS | {"local_game", "tools"}), (
                name
            )


def test_protocol_depends_on_neither_side():
    for name, side, imports in _modules():
        if side == "protocol":
            assert not imports & (CLIENT_SIDE | SERVER_SIDE | GRAPHICS), name


def test_only_the_launcher_joins_both_sides():
    users = {name for name, _, imports in _modules() if "local_game" in imports}
    assert users <= {"rpg_box.py", "master_fsm.py"}
