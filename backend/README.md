# QuickShip backend

This directory contains the QuickShip Django backend, Ordering domain/application/infrastructure layers, and REST API. See the [repository README](../README.md) for setup, startup, validation commands, and troubleshooting.

The development server uses `quickship_config.settings.local` by default. Fast backend tests use `quickship_config.settings.test` and SQLite; the domain and application suites run without Django initialization. PostgreSQL persistence and API integration tests use `quickship_config.settings.postgres_test` and `backend/pytest-postgres.ini`; they require PostgreSQL and a user allowed to create a temporary test database. Anonymous API access and the settings-backed sample product reader are development-only.
