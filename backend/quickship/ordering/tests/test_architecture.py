"""Architecture guard for framework-independent domain packages."""

import ast
import sys
from pathlib import Path

import pytest

FORBIDDEN_IMPORT_ROOTS = {
    "aiohttp",
    "boto3",
    "botocore",
    "django",
    "http",
    "httpx",
    "httplib2",
    "peewee",
    "redis",
    "requests",
    "sqlalchemy",
    "sqlmodel",
    "tortoise",
    "urllib",
    "urllib3",
}


def _domain_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _imported_modules(tree: ast.Module) -> list[str]:
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.append(node.module)
        elif isinstance(node, ast.Call):
            is_dynamic_import = (
                isinstance(node.func, ast.Name) and node.func.id in {"__import__", "import_module"}
            ) or (isinstance(node.func, ast.Attribute) and node.func.attr == "import_module")
            if is_dynamic_import and node.args and isinstance(node.args[0], ast.Constant):
                if isinstance(node.args[0].value, str):
                    modules.append(node.args[0].value)
    return modules


def test_domain_code_does_not_import_frameworks_or_io_clients() -> None:
    violations: list[str] = []
    domain_files = sorted(_domain_root().glob("*/domain/**/*.py"))

    assert domain_files, "Expected at least one bounded context domain package"
    for source_file in domain_files:
        tree = ast.parse(source_file.read_text(encoding="utf-8"), filename=str(source_file))
        for module_name in _imported_modules(tree):
            root_module = module_name.split(".", maxsplit=1)[0]
            if root_module in FORBIDDEN_IMPORT_ROOTS:
                violations.append(f"{source_file}: imports forbidden module {module_name}")

    assert not violations, "Domain architecture violations:\n" + "\n".join(violations)


def test_standalone_domain_suite_does_not_load_django(
    request: pytest.FixtureRequest,
) -> None:
    if request.config.pluginmanager.get_plugin("django") is None:
        assert "django" not in sys.modules
