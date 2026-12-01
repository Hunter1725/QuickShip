# QuickShip backend

This directory contains the Phase 1 Django backend. See the [repository README](../README.md) for prerequisites, environment setup, local and Docker startup, validation commands, and troubleshooting.

The development server uses `quickship_config.settings.local` by default. Tests use `quickship_config.settings.test` and SQLite so the health endpoint test suite can run without a local PostgreSQL service.
