---
description: Format and lint all Python files
agent: build
---

Run ruff check with fixes, then ruff format, then pylint:

```bash
DJANGO_ENV=local pipenv run ruff check --fix .
DJANGO_ENV=local pipenv run ruff format .
DJANGO_ENV=local pipenv run pylint --load-plugins pylint_django --load-plugins pylint_django.checkers.migrations --django-settings-module=server.settings $(git ls-files '*.py')
```

Fix any issues found in order. Start with ruff errors, then format issues, then pylint warnings.
