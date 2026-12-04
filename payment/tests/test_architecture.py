"""Architecture rules for Payment domain and application packages."""

import ast
from pathlib import Path

PAYMENT_ROOT = Path(__file__).resolve().parents[1] / "payment_service"
FORBIDDEN_FRAMEWORKS = {"django", "fastapi", "sqlalchemy", "psycopg", "redis", "boto3"}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.split(".")[0])
            if node.module.startswith("payment_service."):
                found.add(node.module)
    return found


def test_domain_has_no_framework_or_outer_layer_imports() -> None:
    for path in (PAYMENT_ROOT / "domain").rglob("*.py"):
        imports = _imports(path)
        assert imports.isdisjoint(FORBIDDEN_FRAMEWORKS), path
        assert not any(
            name.startswith("payment_service.application")
            or name.startswith("payment_service.infrastructure")
            or name.startswith("payment_service.presentation")
            for name in imports
        ), path


def test_application_has_no_framework_or_infrastructure_imports() -> None:
    for path in (PAYMENT_ROOT / "application").rglob("*.py"):
        imports = _imports(path)
        assert imports.isdisjoint(FORBIDDEN_FRAMEWORKS), path
        assert not any(
            name.startswith("payment_service.infrastructure")
            or name.startswith("payment_service.presentation")
            for name in imports
        ), path
