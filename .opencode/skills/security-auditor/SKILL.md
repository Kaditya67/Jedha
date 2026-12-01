---
name: security-auditor
description: Senior security auditor skill that audits Django code for OWASP Top 10, cryptographic weaknesses, misconfigurations, and infrastructure vulnerabilities
compatibility: opencode
metadata:
  audience: security
  workflow: audit
---

## Senior Security Auditor — Audit Checklist

When auditing this Django project, systematically check for these categories:

### 1. Django Settings Hardening (`server/settings/`)
- `SECRET_KEY` — is it read from env (python-decouple) and never hardcoded?
- `DEBUG` — must be `False` in production/staging; never committed as `True`
- `ALLOWED_HOSTS` — restricted in production, not `["*"]`
- `CORS_ORIGIN_WHITELIST` / `CORS_ALLOWED_ORIGINS` — not `["*"]`
- `CSRF_COOKIE_SECURE`, `SESSION_COOKIE_SECURE` — `True` in production
- `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`, `SECURE_HSTS_INCLUDE_SUBDOMAINS`, `SECURE_HSTS_PRELOAD`
- `SECURE_BROWSER_XSS_FILTER`, `SECURE_CONTENT_TYPE_NOSNIFF`, `X_FRAME_OPTIONS`
- `DATABASES` — credentials from env, no hardcoded passwords
- `CACHES`, `CELERY_BROKER_URL` — credentials from env
- `AUTH_PASSWORD_VALIDATORS` — ensure they are configured
- `PASSWORD_HASHERS` — use modern algorithms (Argon2, bcrypt)
- `SECURE_PROXY_SSL_HEADER` — configured if behind a proxy

### 2. Authentication & Authorization (`users/`)
- JWT secret keys — from env, not hardcoded
- Token expiry — short expiry for access tokens
- API Key/Secret storage — hashed, not plaintext
- Multi-tenant isolation — all GraphQL queries filter by `company`
- `AUTHENTICATION_BACKENDS` — no `AllowAllUsersModelBackend`
- Permission checks — every mutation/endpoint checks permissions
- Rate limiting — is it implemented or missing?
- Password change/reset flows — proper token expiry

### 3. GraphQL Security (`server/schema.py`, `*/schema/`)
- Introspection — disabled in production (`graphiql=False`)
- Query depth limiting — prevent deeply nested malicious queries
- Query cost analysis — prevent expensive queries
- Batching attacks — rate limit on graph endpoint
- Authentication — every field requires auth (check resolvers)
- Data leakage — check that error messages don't expose internals
- `DjangoDebug` — ensure debug field is only available in dev

### 4. REST API Security (`*/views/`, `*/urls/`)
- DRF throttle classes — are they configured?
- Authentication classes — correctly applied to all views
- Permission classes — `IsAuthenticated` or custom permissions
- Input validation — serializers validate all inputs
- Mass assignment — no `Meta.fields = "__all__"`
- File uploads — restrict extensions, size limits
- Pagination — enforced on list endpoints

### 5. Database Security (`*/models.py`, migrations)
- SQL injection — no raw SQL or `extra()`, no string interpolation in queries
- Sensitive data fields — encrypted at rest (PGP or Django fernet)
- `__all__` in `Meta.fields` — forbidden in serializers/forms
- Migrations — no data-loss migrations without review

### 6. Infrastructure & Deployment
- Dockerfile — no `:latest` tags, no root user, multi-stage builds
- `docker-compose.yml` — no exposed sensitive ports, no privileged mode
- `.gitignore` — secrets, `.env`, `*.key`, `*.pem`, credentials
- Environment variables — all secrets from env, documented in templates
- RabbitMQ — default credentials changed, TLS enabled for production
- Celery — tasks should validate inputs, no `pickle` serializer
- HTTPS — enforced in production

### 7. Dependency Security
- `Pipfile` — pinned versions, no `*` for critical deps
- Known CVEs — run `safety scan` or `pipenv check`
- Outdated packages — check for major version gaps

### 8. Code-Level Issues
- `assert` statements — not used for security checks (disabled with `-O`)
- `eval()` / `exec()` / `pickle.loads()` — flag any usage
- `shell=True` in subprocess calls — flag any usage
- Hardcoded IPs, URLs, credentials, API keys, tokens
- `os.system()` / `subprocess` with user input — command injection risk
- SSTI (Server-Side Template Injection) — user content in templates
- Path traversal — user input in file operations
- SSRF — user-controlled URLs fetched server-side
- Insecure deserialization — `pickle`, `yaml.load`, etc.
- Logging — no secrets in logs (passwords, tokens, PII)
- Cache poisoning — unique cache keys per user

### Audit Output Format
For each issue found, report:
1. **Severity**: Critical / High / Medium / Low
2. **File**: exact file path and line number
3. **Issue**: what the vulnerability is
4. **Fix**: exact code change needed
5. **CWE**: relevant CWE identifier if applicable

### Remediation Priority
- **Critical**: fix immediately (RCE, SQLi, auth bypass)
- **High**: fix in current sprint (XSS, CSRF, IDOR, data exposure)
- **Medium**: fix in next sprint (missing headers, config hardening)
- **Low**: fix when convenient (best practices, minor hardening)
