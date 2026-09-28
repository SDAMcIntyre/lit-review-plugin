"""Shared API-key loader for the lit-review scripts.

Each project says which key file it uses. keys_setup.py (run by the user) writes the
file's path into lit-review/.keyfile next to this scripts folder. The key file itself
lives wherever the user keeps it - it is never copied into the project.

Lookup: the path in the environment variable RESEARCH_APIS_ENV (override), else the
path in lit-review/.keyfile. Nothing else is searched, and project .env files are not
read unless the user explicitly chose one. Values already set in the process
environment take precedence. Nothing in this module ever prints a key value.
"""

from __future__ import annotations

import os
import re
import stat
import sys
from pathlib import Path

_SOURCE: str | None = None


POINTER = Path(__file__).resolve().parent.parent / ".keyfile"   # lit-review/.keyfile


def pointer_target() -> Path | None:
    try:
        line = POINTER.read_text(encoding="utf-8").strip().splitlines()[0].strip()
    except (OSError, IndexError):
        return None
    return Path(line).expanduser() if line else None


def _candidates() -> list[Path]:
    c: list[Path] = []
    if os.environ.get("RESEARCH_APIS_ENV"):
        c.append(Path(os.environ["RESEARCH_APIS_ENV"]).expanduser())
    target = pointer_target()
    if target:
        c.append(target)
    return c


def _parse(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:]
        k, v = line.split("=", 1)
        v = v.strip()
        q = re.match(r"""^(["'])(.*?)\1\s*(#.*)?$""", v)
        if q:  # "quoted value"  # optional comment
            v = q.group(2)
        else:
            v = re.split(r"\s+#", v, maxsplit=1)[0].strip()  # inline comment
        out[k.strip()] = v
    return out


def load() -> str:
    """Load the first key file found into os.environ. Returns its path (or a note)."""
    global _SOURCE
    if _SOURCE is not None:
        return _SOURCE
    env = os.environ.get("RESEARCH_APIS_ENV")
    if env and not Path(env).expanduser().is_file():
        raise SystemExit(f"RESEARCH_APIS_ENV points to {env}, which does not exist - fix or unset it.")
    for p in _candidates():
        if p.is_file():
            try:
                mode = p.stat().st_mode
                if os.name != "nt" and mode & (stat.S_IRGRP | stat.S_IROTH):
                    print(f"WARNING: {p} is readable by other users. Run: chmod 600 '{p}'",
                          file=sys.stderr)
            except OSError:
                pass
            for k, v in _parse(p).items():
                os.environ.setdefault(k, v)
            _SOURCE = str(p)
            return _SOURCE
    tgt = pointer_target()
    _SOURCE = (f"(key file set for this project not found: {tgt})" if tgt else
               "(no key file set up for this project - run keys_setup.py)")
    return _SOURCE


class MissingKeyError(RuntimeError):
    def __init__(self, name: str):
        super().__init__(f"{name} is not set - add it to your key file ({_SOURCE})")
        self.name = name


def get(name: str, required: bool = False) -> str:
    load()
    val = os.environ.get(name, "").strip()
    if required and not val:
        raise MissingKeyError(name)
    return val


def redact(text: str) -> str:
    """Remove key values from error messages / URLs before printing or logging."""
    text = re.sub(r"(?i)(api_?key|apikey|insttoken|key)=([^&\s'\"]+)", r"\1=<redacted>", str(text))
    for k, v in os.environ.items():
        if v and len(v) >= 8 and any(s in k for s in ("KEY", "TOKEN", "SECRET")):
            text = text.replace(v, "<redacted>")
    return text


def email() -> str:
    return get("EMAIL") or get("CONTACT_EMAIL") or ""


VERSION = (Path(__file__).resolve().parent / "VERSION").read_text(encoding="utf-8").strip()


def user_agent() -> str:
    e = email()
    return f"lit-review-plugin/{VERSION} (mailto:{e})" if e else f"lit-review-plugin/{VERSION}"
