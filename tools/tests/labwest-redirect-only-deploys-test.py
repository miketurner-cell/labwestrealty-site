#!/usr/bin/env python3
"""STRICT 5202 (D-1202-12 A16, Q-1201-sites-17 option G): labwestrealty.com only 301s to the hub, so a production deploy happens only
when netlify.toml, _redirects or anything under netlify/ changes. Offline.

Extracts the [build] ignore script from netlify.toml and runs it with `sh` in throw-away git repos with the env Netlify sets
(CONTEXT, CACHED_COMMIT_REF, COMMIT_REF). Exit 0 = Netlify skips the build; exit 1 = it builds. Pins:
  - range touching netlify.toml, _redirects or netlify/**                    -> BUILD (even among other files)
  - range touching only pages, js, tools, .github, docs                      -> SKIP
  - deploy previews, no cached ref, unknown ref, same-commit range           -> BUILD (fail toward building)
Nothing is deployed. Exit 1 on regression."""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
toml = (ROOT / "netlify.toml").read_text(encoding="utf-8")
m = re.search(r'\n\s*ignore = """\n(.*?)"""', toml, re.S)
if not m:
    print("FAIL: no [build] ignore script in netlify.toml")
    sys.exit(1)
SCRIPT = m.group(1)
try:
    import tomllib
    assert tomllib.loads(toml)["build"]["ignore"] == SCRIPT, "extracted script differs from the parsed TOML value"
except ImportError:
    pass
fails = []


def check(msg, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + msg + ("" if cond else f"  [{detail}]"))
    if not cond:
        fails.append(msg)


def git(cwd, *a):
    env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null",
               GIT_AUTHOR_NAME="t", GIT_COMMITTER_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_EMAIL="t@example.invalid")
    r = subprocess.run(["git", *a], cwd=cwd, env=env, capture_output=True, text=True)
    assert r.returncode == 0, (a, r.stderr)
    return r.stdout.strip()


def commit(cwd, *paths):
    for path in paths:
        p = Path(cwd) / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(p.read_text() + "x\n" if p.exists() else "x\n")
    git(cwd, "add", "-A")
    git(cwd, "commit", "-q", "-m", "c")
    return git(cwd, "rev-parse", "HEAD")


def ignore(cwd, cached, head, context="production"):
    env = dict(os.environ, CONTEXT=context, COMMIT_REF=head)
    env.pop("CACHED_COMMIT_REF", None)
    if cached is not None:
        env["CACHED_COMMIT_REF"] = cached
    return subprocess.run(["sh", "-c", SCRIPT], cwd=cwd, env=env, capture_output=True, text=True).returncode


with tempfile.TemporaryDirectory() as td:
    git(td, "init", "-q", "-b", "main")
    base = commit(td, "index.html", "netlify.toml", "_redirects")
    c1 = commit(td, "pages/labrador-west.html")
    check("a page-only commit SKIPS", ignore(td, base, c1) == 0, ignore(td, base, c1))
    c2 = commit(td, "tools/x.py", ".github/workflows/a.yml", "js/a.js", "docs/a.md")
    check("tools, .github, js and docs only SKIP", ignore(td, c1, c2) == 0)
    c3 = commit(td, "netlify.toml")
    check("netlify.toml change BUILDS", ignore(td, c2, c3) == 1)
    c4 = commit(td, "_redirects")
    check("_redirects change BUILDS", ignore(td, c3, c4) == 1)
    c5 = commit(td, "netlify/functions/f.ts")
    check("a file under netlify/ BUILDS", ignore(td, c4, c5) == 1)
    c6 = commit(td, "pages/b.html", "_redirects")
    check("a redirect change among other files BUILDS", ignore(td, c5, c6) == 1)
    c7 = commit(td, "pages/c.html")
    check("a range with a redirect change then a page commit BUILDS", ignore(td, c5, c7) == 1)
    c8 = commit(td, "my_redirects", "docs/netlify/readme.md", "pages/_redirects.html")
    check("look-alike names (not at the repo root) SKIP", ignore(td, c7, c8) == 0, ignore(td, c7, c8))
    c9 = commit(td, "pages/d.html")
    check("a page-only range after the redirect commits SKIPS", ignore(td, c7, c9) == 0)
    check("deploy previews always BUILD", ignore(td, c1, c2, "deploy-preview") == 1)
    check("no cached ref BUILDS", ignore(td, None, c2) == 1)
    check("an empty range (same commit) BUILDS", ignore(td, c2, c2) == 1)
    check("an unknown cached ref (shallow clone) BUILDS", ignore(td, "0" * 40, c2) == 1)
print(f"{len(fails)} failure(s)")
sys.exit(1 if fails else 0)
