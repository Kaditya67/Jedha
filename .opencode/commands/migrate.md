---
description: Create and apply database migrations
agent: build
---

Run makemigrations and migrate:

```bash
DJANGO_ENV=local pipenv run python manage.py makemigrations
DJANGO_ENV=local pipenv run python manage.py migrate
```

Explain what changed in the migrations.
