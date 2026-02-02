import os
from typing import Optional


def load_dotenv(path: str = ".env", *, override: bool = False) -> bool:
    """
    Minimal .env loader (no external deps).
    - Supports KEY=VALUE (optionally quoted with ' or ").
    - Ignores blank lines and comments starting with #.
    - By default does not override existing environment variables.
    """
    if not path or not os.path.exists(path):
        return False

    def _strip_quotes(value: str) -> str:
        if len(value) >= 2 and ((value[0] == value[-1] == '"') or (value[0] == value[-1] == "'")):
            return value[1:-1]
        return value

    with open(path, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[len("export ") :].lstrip()
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = _strip_quotes(value.strip())
            if not key:
                continue
            if not override and key in os.environ:
                continue
            os.environ[key] = value
    return True


def getenv_any(*keys: str, default: Optional[str] = None) -> Optional[str]:
    for k in keys:
        v = os.environ.get(k)
        if v is not None and str(v).strip() != "":
            return v
    return default

