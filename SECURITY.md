# django-fusion Security Documentation

## Overview

This document describes the security features, configuration options, and best practices for deploying django-fusion in production environments.

## Security Features

### 1. CSRF Protection

django-fusion provides comprehensive CSRF protection for HTMX-based interactions:

- **HTMX CSRF Tag**: `{% htmx_csrf %}` emits a hidden input with `X-CSRFToken` header
- **Form Templates**: All built-in form templates include `{% csrf_token %}`
- **Action Validation**: `routes/actions.py` validates CSRF tokens on state-changing requests
- **Middleware Integration**: Works with Django's built-in `CsrfViewMiddleware`

**Configuration**:
```python
# Settings for CSRF
CSRF_COOKIE_SECURE = True          # HTTPS only
CSRF_COOKIE_HTTPONLY = True        # No JS access
CSRF_TRUSTED_ORIGINS = ["https://yourdomain.com"]
```

### 2. SSRF Protection

The HTTP client (`core.http_client.Client`) implements Server-Side Request Forgery protection:

- **Blocks RFC 1918 private ranges**: `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`
- **Blocks loopback**: `127.0.0.0/8`, `::1`
- **Blocks link-local**: `169.254.0.0/16`, `fe80::/10`
- **Blocks metadata endpoints**: `169.254.169.254`, `metadata.google.internal`
- **Blocks ULA ranges**: `fc00::/7`, `fd00::/8`

**Usage**:
```python
from django_fusion.core.http_client import Client

# Default: SSRF protection enabled
client = Client(base_url="https://api.example.com")

# For trusted internal services
client = Client(base_url="http://internal-service", allow_private_ips=True)
```

### 3. Security Headers

The `HtmxResponseMixin` automatically applies security headers:

| Header | Default Value | Purpose |
|--------|---------------|---------|
| `Content-Security-Policy` | Restrictive default (see below) | Prevents XSS/injection |
| `X-Frame-Options` | `DENY` | Prevents clickjacking |
| `X-Content-Type-Options` | `nosniff` | Prevents MIME sniffing |
| `X-XSS-Protection` | `1; mode=block` | Legacy XSS protection |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | Controls referrer info |
| `Strict-Transport-Security` | `max-age=31536000; includeSubDomains` | Enforces HTTPS |

**Default CSP**:
```
default-src 'self';
style-src 'self' 'unsafe-inline';
script-src 'self';
img-src 'self' data:;
font-src 'self';
connect-src 'self';
frame-ancestors 'none';
base-uri 'self';
form-action 'self'
```

**Customization**:
```python
# settings.py
FUSION_CSP = "default-src 'self'; script-src 'self' https://cdn.example.com"
FUSION_HSTS_MAX_AGE = 31536000
FUSION_HSTS_INCLUDE_SUBDOMAINS = True
FUSION_HSTS_PRELOAD = False
FUSION_REFERRER_POLICY = "strict-origin-when-cross-origin"
FUSION_PERMISSIONS_POLICY = "geolocation=(), microphone=()"
FUSION_X_FRAME_OPTIONS = "DENY"
```

**Per-View Override**:
```python
from django_fusion.routes.http.response import HtmxResponseMixin

class MyView(HtmxResponseMixin, View):
    csp_header = "default-src 'self'; script-src 'self' https://trusted.cdn.com"
    security_headers = {
        "X-Frame-Options": "SAMEORIGIN",
        "Permissions-Policy": "camera=()",
    }
```

### 4. Debug Tools Production Guard

The `debug_tools` plugin requires **dual opt-in** to prevent accidental production exposure:

```python
# settings.py - BOTH required
DEBUG = True
ALLOW_DEBUG_TOOLS = True  # Explicit opt-in
```

If either is missing/False, all debug tools are completely disabled (no URLs mounted, no middleware added).

### 5. Template Field Sandbox

The `template_fields` engine provides safe dynamic template rendering:

- No `eval`/`exec` or arbitrary code execution
- Allowlist-based root variable access
- HTML escaping by default
- Bounded string/list sizes to prevent DoS
- Unknown filters raise errors (fail loud)

```python
from django_fusion.template_fields.engine import TemplateFieldEngine

engine = TemplateFieldEngine(
    max_string_length=10_000,
    max_list_items=100,
    auto_escape=True  # Default
)
result = engine.render("Hello {{ user.name }}", {"user": {"name": "John"}})
```

### 6. Attribute Sanitization

The component attribute system (`comp.attributes`) prevents XSS through attributes:

- **Blocks all event handlers**: `onclick`, `onerror`, `onload`, etc.
- **HTML-escapes all values**
- **Trusted Alpine expressions**: Only explicitly registered expressions allowed
- **ARIA allowlist**: Only known accessibility attributes permitted
- **Data attributes**: Preserved but escaped

### 7. JWT Token Security

The API authentication system (`plugins.apis.auth`) implements secure JWT handling:

- **Access tokens**: 1-hour default TTL
- **Refresh tokens**: 30-day default TTL
- **Strict claims**: `sub`, `iat`, `exp` required
- **Issuer/audience validation**: Configurable
- **Token type enforcement**: Refresh tokens rejected for API calls
- **User validation**: Checks `is_active`, profile role/workspace
- **Rotation**: Refresh tokens rotated on use

### 8. Authorization Layers

Multiple authorization enforcement points:

1. **`RoleBasedAccessMiddleware`**: URL-rule and view-attribute based
2. **`SiteMiddleware`**: Module/app `has_view_permission()` checks
3. **`RoutableComponent.has_permission()`**: Django permission system
4. **`DjangoPermissionAdapter`**: API-level permission checks

## Production Deployment Checklist

### Required Settings

```python
# settings/production.py

# Django security
DEBUG = False
SECRET_KEY = env("DJANGO_SECRET_KEY")  # Never hardcode
ALLOWED_HOSTS = ["yourdomain.com", "www.yourdomain.com"]

# HTTPS enforcement
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# django-fusion specific
ALLOW_DEBUG_TOOLS = False  # Critical: must be False in production

# Content Security Policy (customize for your assets)
FUSION_CSP = """
    default-src 'self';
    style-src 'self' 'unsafe-inline' https://fonts.googleapis.com;
    script-src 'self' https://cdn.yourdomain.com;
    img-src 'self' data: https://yourdomain.com;
    font-src 'self' https://fonts.gstatic.com;
    connect-src 'self' https://api.yourdomain.com;
    frame-ancestors 'none';
    base-uri 'self';
    form-action 'self'
"""

# HTTP client SSRF protection (enabled by default)
# For internal services that need private IP access:
# INTERNAL_SERVICE_ALLOW_PRIVATE_IPS = True
```

### Security Headers Verification

After deployment, verify headers are present:

```bash
curl -I https://yourdomain.com/ | grep -E "Content-Security-Policy|X-Frame|X-Content|Strict-Transport|Referrer|Permissions"
```

Expected output:
```
Content-Security-Policy: default-src 'self'; ...
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
Strict-Transport-Security: max-age=31536000; includeSubDomains
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: ...
```

### Dependency Scanning

Run regularly:

```bash
# Python dependencies
pip-audit

# Or with uv
uv pip install pip-audit && uvx pip-audit

# Container scanning (if using Docker)
trivy image your-image:tag
```

### Monitoring & Logging

Configure structured logging for security events:

```python
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "()": "pythonjsonlogger.jsonlogger.JsonFormatter",
            "format": "%(asctime)s %(levelname)s %(name)s %(message)s",
        },
    },
    "handlers": {
        "security_file": {
            "level": "WARNING",
            "class": "logging.handlers.RotatingFileHandler",
            "filename": "/var/log/django/security.log",
            "maxBytes": 10485760,
            "backupCount": 10,
            "formatter": "json",
        },
    },
    "loggers": {
        "django.request.errors": {
            "handlers": ["security_file"],
            "level": "ERROR",
            "propagate": False,
        },
        "django_fusion.core.middlewares.access": {
            "handlers": ["security_file"],
            "level": "WARNING",
            "propagate": False,
        },
        "django_fusion.core.http_client": {
            "handlers": ["security_file"],
            "level": "WARNING",
            "propagate": False,
        },
    },
}
```

## Threat Model Summary

| Threat | Mitigation |
|--------|------------|
| **XSS** | CSP, attribute sanitization, template auto-escaping |
| **CSRF** | Django CSRF middleware + HTMX CSRF tag + form tokens |
| **SSRF** | HTTP client private IP/metadata blocking |
| **Clickjacking** | `X-Frame-Options: DENY` + CSP `frame-ancestors 'none'` |
| **MIME Sniffing** | `X-Content-Type-Options: nosniff` |
| **Data Exposure** | No PII in library, debug tools gated, error logging without secrets |
| **Privilege Escalation** | Multi-layer authz (middleware, view, component, API) |
| **DoS** | Bounded responses (10MB), timeouts (5s), max list/string sizes |
| **Token Theft** | Short-lived access tokens, rotation, secure flags |

## Incident Response

If a security issue is discovered:

1. **Report**: Email security@structa.cloud
2. **Patch**: Update to latest django-fusion version
3. **Rotate**: Regenerate `SECRET_KEY` and `FUSION_BOLT_JWT_SECRET`
4. **Audit**: Check logs for exploitation attempts
5. **Monitor**: Increase log level temporarily

## Security Contacts

- **Security Issues**: security@structa.cloud
- **Maintainer**: Mahmoud Ezzat Moustafa (dev@structa.cloud)

## Version Support

Security patches are applied to the latest minor version of each major release. Always upgrade to the latest patch version.

## Compliance

django-fusion supports compliance with:
- **SOC 2 Type II**: Access controls, logging, monitoring
- **GDPR**: No personal data processing, privacy middleware available
- **OWASP Top 10**: Mitigations for all categories (see threat model)

## Security Changelog

### v2.0.2
- Added SSRF protection to HTTP client (RFC 1918, metadata endpoints)
- Enhanced security headers (CSP, HSTS, X-Frame, Referrer-Policy, Permissions-Policy)
- Added dual-gate debug tools production guard (`ALLOW_DEBUG_TOOLS`)
- Fixed duplicate error class definitions
- Removed unused variable assignments in ASGI bridge

### v2.0.1
- Template field engine sandbox hardening
- Attribute sanitization matrix tests
- JWT token rotation and validation improvements

### v2.0.0
- Initial security feature set
- CSRF protection for HTMX
- Role-based access middleware
- Secure JWT implementation