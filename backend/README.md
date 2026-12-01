# QuickShip backend

This directory contains the Phase 1 Django backend foundation and Phase 2 pure Python domain packages. See the [repository README](../README.md) for prerequisites, environment setup, local and Docker startup, validation commands, and troubleshooting.

The development server uses `quickship_config.settings.local` by default. Phase 1 tests use `quickship_config.settings.test` and SQLite. The Ordering domain suite has its own pytest configuration, disables pytest-django, and runs without Django settings or a database: `python -m pytest -c backend/pytest-domain.ini backend/quickship/ordering/tests` from the repository root.
