"""Architecture checks for the application and domain dependency direction."""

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
    "rest_framework",
    "sqlalchemy",
    "sqlmodel",
    "tortoise",
    "urllib",
    "urllib3",
}


def _backend_root() -> Path:
    return Path(__file__).resolve().parents[4]


def _application_root() -> Path:
    return _backend_root() / "quickship" / "ordering" / "application"


def _domain_root() -> Path:
    return _backend_root() / "quickship" / "ordering" / "domain"


def _resolve_import(source_file: Path, node: ast.ImportFrom) -> str | None:
    if node.level == 0:
        return node.module
    if node.module is None:
        return None

    package_parts = list(source_file.relative_to(_backend_root()).with_suffix("").parts[:-1])
    parent_length = len(package_parts) - node.level + 1
    resolved_parts = package_parts[:parent_length] + node.module.split(".")
    return ".".join(resolved_parts)


def _imported_modules(source_file: Path) -> list[str]:
    tree = ast.parse(source_file.read_text(encoding="utf-8"), filename=str(source_file))
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module_name = _resolve_import(source_file, node)
            if module_name:
                modules.append(module_name)
        elif isinstance(node, ast.Call):
            is_dynamic_import = (
                isinstance(node.func, ast.Name) and node.func.id in {"__import__", "import_module"}
            ) or (isinstance(node.func, ast.Attribute) and node.func.attr == "import_module")
            if is_dynamic_import and node.args and isinstance(node.args[0], ast.Constant):
                if isinstance(node.args[0].value, str):
                    modules.append(node.args[0].value)
    return modules


def _application_source_files() -> list[Path]:
    return sorted(
        source_file
        for source_file in _application_root().rglob("*.py")
        if "tests" not in source_file.relative_to(_application_root()).parts
    )


def test_application_source_does_not_import_frameworks_or_io_adapters() -> None:
    violations: list[str] = []
    for source_file in _application_source_files():
        for module_name in _imported_modules(source_file):
            root_module = module_name.split(".", maxsplit=1)[0]
            if root_module in FORBIDDEN_IMPORT_ROOTS:
                violations.append(f"{source_file}: imports forbidden module {module_name}")

    assert not violations, "Application architecture violations:\n" + "\n".join(violations)


def test_handlers_depend_on_ordering_domain() -> None:
    handler_files = sorted((_application_root() / "handlers").glob("*.py"))
    imports = [module for path in handler_files for module in _imported_modules(path)]

    assert any(module.startswith("quickship.ordering.domain") for module in imports)


def test_domain_does_not_depend_on_application() -> None:
    violations = [
        f"{source_file}: imports {module_name}"
        for source_file in sorted(_domain_root().rglob("*.py"))
        for module_name in _imported_modules(source_file)
        if module_name.startswith("quickship.ordering.application")
    ]

    assert not violations, "Domain-to-application dependencies found:\n" + "\n".join(violations)


def test_standalone_application_suite_does_not_load_django(
    request: pytest.FixtureRequest,
) -> None:
    if request.config.pluginmanager.get_plugin("django") is None:
        assert "django" not in sys.modules
