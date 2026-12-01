---
name: db-migrations
description: Create and apply Django database migrations with makemigrations, migrate, and troubleshooting
compatibility: opencode
metadata:
  audience: developers
  workflow: database
---

## Migration Workflow

### Basic Commands
```bash
# Create migrations for all apps
DJANGO_ENV=local pipenv run python manage.py makemigrations

# Create migrations for a specific app
DJANGO_ENV=local pipenv run python manage.py makemigrations <app_name>

# Apply migrations
DJANGO_ENV=local pipenv run python manage.py migrate

# Apply a specific app's migrations
DJANGO_ENV=local pipenv run python manage.py migrate <app_name>

# Apply to a specific migration number
DJANGO_ENV=local pipenv run python manage.py migrate <app_name> <migration_number>
```

### Rollback
```bash
# Rollback an app to a previous migration
DJANGO_ENV=local pipenv run python manage.py migrate <app_name> <previous_migration_number>

# Rollback all migrations for an app
DJANGO_ENV=local pipenv run python manage.py migrate <app_name> zero
```

### Troubleshooting

#### Migration conflicts
When two branches create migrations with the same number:
```bash
DJANGO_ENV=local pipenv run python manage.py makemigrations --merge
```

#### Fake migrations
Mark a migration as applied without running SQL (for existing tables):
```bash
DJANGO_ENV=local pipenv run python manage.py migrate --fake <app_name> <migration_number>
```

#### Show SQL
Preview SQL without running it:
```bash
DJANGO_ENV=local pipenv run python manage.py sqlmigrate <app_name> <migration_number>
```

#### Check migration plan
```bash
DJANGO_ENV=local pipenv run python manage.py showmigrations
```

### Conventions
- Run both `makemigrations` and `migrate` together as one step
- Always review generated migrations before committing
- Use `--name` flag for descriptive migration names: `python manage.py makemigrations <app_name> --name add_field_to_model`
- Migration files are committed to version control
- The `server/models.py` BaseModel provides `created_at` and `updated_at` fields — subclasses get these automatically
