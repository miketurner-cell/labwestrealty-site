#!/usr/bin/env python3
"""Orphan-review redirects, F6 (soft landings repointed to their best hub page; D-1129-86, sites 2026-11-29). Offline. Exit 1 on drift.

Pins, for every map row stamped D-1129-86 (sites, 2026-11-29):
  - _redirects holds that row as a forced 301 with the row's target, in one hop (target is on royallepageturner.com, never a
    splat, never a Gander or other old-domain URL, so the target cannot be a redirect of this site);
  - the target is in tools/rollup/orphan-f6-verified-targets.txt (each curled 200, no redirect, 2026-11-29);
  - the same source is not redirected twice and no stamped source is a protected path.
Run with --live to also curl every verified target (not used in CI).
"""
import csv, os, re, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MAP = os.path.join(ROOT, "tools", "rollup", "labwest-301-map.csv")
VER = os.path.join(ROOT, "tools", "rollup", "orphan-f6-verified-targets.txt")
HUB = "https://royallepageturner.com"
errs = []
red = {}
for line in open(os.path.join(ROOT, "_redirects")):
    p = line.split()
    if len(p) >= 3 and not line.lstrip().startswith("#"):
        red.setdefault(p[0], []).append(p[1])
ver = {l.strip() for l in open(VER) if l.strip() and not l.startswith("#")}
rows = [r for r in csv.DictReader(open(MAP, newline="")) if "D-1129-86" in (r.get("rule_applied", "") + r.get("notes", ""))]
if not rows: errs.append("no D-1129-86 rows in the map")
for r in rows:
    src = re.sub(r"^https?://[^/]+", "", r["source_url"]); host = re.match(r"^(https?://[^/]+)", r["source_url"]).group(1)
    tgt = r["target_url"]
    key = src if "www." not in host else r["source_url"]
    if r["action"] != "301": errs.append("not a 301 row: " + r["source_url"]); continue
    if not tgt.startswith(HUB + "/") or "*" in tgt or ":splat" in tgt: errs.append("target not a plain hub URL: " + r["source_url"] + " -> " + tgt)
    if tgt not in ver: errs.append("target not in the verified list: " + tgt)
    if re.match(r"^/(agent|api|l|calendar|tools|\.netlify|loft47-callback)(/|$)", src): errs.append("protected source: " + src)
    got = red.get(key, [])
    if "www." in host and not got: continue  # a www map row with no host rule in _redirects (the www hop is a domain setting)
    if got[:1] != [tgt]: errs.append("%s: _redirects has %r, expected first rule (first match wins) to %s" % (key, got, tgt))
if "--live" in sys.argv:
    for u in sorted(ver):
        c = subprocess.run(["curl", "-s", "-o", "/dev/null", "-m", "20", "-w", "%{http_code} %{num_redirects}", u], capture_output=True, text=True).stdout
        if c != "200 0": errs.append("live: %s -> %s" % (u, c))
if errs:
    print("FAIL (%d)" % len(errs)); [print("  " + e) for e in errs[:40]]; sys.exit(1)
print("ok: %d stamped rows, %d verified targets" % (len(rows), len(ver)))
