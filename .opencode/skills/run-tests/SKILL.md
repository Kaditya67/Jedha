---
name: run-tests
description: Run tests for fast-django-template with proper environment setup, debug SQL, and failure analysis
compatibility: opencode
metadata:
  audience: developers
  workflow: testing
---

## How to Run Tests

### Full Test Suite
```bash
DJANGO_ENV=local pipenv run python -Wa manage.py test --noinput --verbosity 2 --failfast --debug-sql
```

Flags explained:
- `-Wa` — turn DeprecationWarnings into errors
- `--noinput` — skip confirmation prompts
- `--verbosity 2` — detailed test output
- `--failfast` — stop on first failure
- `--debug-sql` — print SQL queries for each test

### Run Specific App Tests
```bash
DJANGO_ENV=local pipenv run python -Wa manage.py test <app_name>.tests --noinput --verbosity 2 --failfast --debug-sql
```

### Run Specific Test
```bash
DJANGO_ENV=local pipenv run python -Wa manage.py test <app_name>.tests.<TestClass>.<test_method> --noinput --verbosity 2 --debug-sql
```

### Environment Setup
- Tests that touch RabbitMQ (e.g. `check_rabbitmq`) are mocked at the view level; a live broker is only needed for manual pub/sub testing.
- Test environment uses `DJANGO_ENV=test` in CI (see `.gitlab-ci.yml`)
- The `server/settings/environments/test.py` configures test-specific settings

### SQL Debugging
With `--debug-sql`, each test shows the SQL queries executed. Use this to:
- Detect N+1 query problems
- Verify query count in performance-sensitive tests
- Confirm correct filter/join behavior

### CI Context
Tests run in GitLab CI with PostgreSQL and RabbitMQ services. The CI test stage:
1. Installs dependencies via `pipenv install --system`
2. Runs `safety scan` for vulnerability checks
3. Runs `manage.py diffsettings` to verify config
4. Runs `manage.py migrate` and then the full test suite with `--keepdb`
