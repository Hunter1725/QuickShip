# QuickShip backend

This directory contains the Phase 1 Django backend foundation and Phase 2 pure Python domain packages. See the [repository README](../README.md) for prerequisites, environment setup, local and Docker startup, validation commands, and troubleshooting.

The development server uses `quickship_config.settings.local` by default. Phase 1 tests use `quickship_config.settings.test` and SQLite. The Ordering domain and application suites each have a pytest configuration that disables pytest-django and runs without Django settings or a database. From the repository root, run the domain suite with `python -m pytest -c backend/pytest-domain.ini backend/quickship/ordering/tests` and the application suite with `python -m pytest -c backend/pytest-application.ini backend/quickship/ordering/application/tests`.
