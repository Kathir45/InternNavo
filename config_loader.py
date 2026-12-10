"""Read the project's .env without changing it or exposing credentials."""
import os, re
from pathlib import Path


def load_env(path, environ=None):
    environ = os.environ if environ is None else environ
    path = Path(path)
    if not path.is_file():
        return False
    # Windows PowerShell may write UTF-8 BOM or UTF-16 .env files.
    raw = path.read_bytes()
    encoding = 'utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig'
    for line in raw.decode(encoding).splitlines():
        match = re.fullmatch(r'\s*(?:export\s+)?([A-Za-z_][A-Za-z_0-9]*)\s*=\s*(.*?)\s*', line)
        if not match:
            continue
        key, value = match.groups()
        if len(value) >= 2 and value[0] in ('"', "'") and value[-1] == value[0]:
            value = value[1:-1]
        # Empty inherited environment variables must not hide a configured file value.
        if not environ.get(key, '').strip():
            environ[key] = value
    return True


def present(value):
    value = (value or '').strip()
    return bool(value and not value.upper().startswith(('YOUR_', 'CHANGE-ME', 'REPLACE_ME')))
