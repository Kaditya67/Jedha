---
description: Run full test suite with debug SQL
agent: build
---

Run the full test suite:

```
DJANGO_ENV=local pipenv run python -Wa manage.py test --noinput --verbosity 2 --failfast --debug-sql
```

Focus on failures and suggest fixes. Show the SQL queries for any failing tests.
