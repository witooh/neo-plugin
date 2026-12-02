#!/usr/bin/env python3
"""Screenshot a built page with headless Chrome: one image per section and one per flow.

Usage: screenshot.py <page.html> --out <dir>

Writes light-<section>.png, flow-<id>.png (first step open), dark-*.png and mobile-*.png (a real 390 px
viewport, first 2400 px).
Exit 0 ok, 2 when no Chrome is found (skip the visual check and say so).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

CHROMES = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
           "google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]
SECTIONS = ["s-arch", "s-db", "s-terms", "s-caps"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("page")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    chrome = next((c for c in (shutil.which(x) or (x if os.path.exists(x) else None) for x in CHROMES) if c), None)
    if not chrome:
        print("screenshot: no Chrome or Chromium found")
        return 2
    page = open(a.page, encoding="utf-8").read()
    d = json.loads(re.search(r'id="explain-data">(.*?)</script>', page, re.S).group(1))
    os.makedirs(a.out, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="explain-shot-")

    def run(url, dark, *args):
        return subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                               f"--user-data-dir={tmp}/profile", f"--blink-settings=preferredColorScheme={0 if dark else 1}",
                               "--virtual-time-budget=4000", *args, url], text=True, capture_output=True, timeout=120).stdout

    def variant(section, flow):
        """A copy of the page showing one section; its title carries the rendered height."""
        hide = ",".join(["header", "nav", "footer"] + [f"#{s}" for s in SECTIONS + ["s-flow"] if s != section])
        js = (f"pickFlow({json.dumps(flow)});" if flow else "") + "document.title='H'+document.documentElement.scrollHeight;"
        f = os.path.join(tmp, f"{section}-{flow or ''}.html")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(page.replace("</body>", f"<style>{hide}{{display:none!important}}#fpanel{{max-height:none!important}}</style><script>{js}</script></body>"))
        return f

    def shot(name, section, flow=None, dark=False, mobile=False):
        f = variant(section, flow)
        out = os.path.join(os.path.abspath(a.out), name + ".png")
        if mobile:
            w = os.path.join(tmp, "m.html")
            with open(w, "w", encoding="utf-8") as fh:
                fh.write(f'<body style="margin:0;background:#888"><iframe src="file://{f}" '
                         'style="width:390px;height:2400px;border:0;display:block;background:#fff"></iframe></body>')
            run(f"file://{w}", dark, "--window-size=600,2400", f"--screenshot={out}")
        else:
            m = re.search(r"<title>H(\d+)</title>", run(f"file://{f}", dark, "--window-size=1400,600", "--dump-dom"))
            h = min(int(m.group(1)) + 40 if m else 3000, 16000)
            run(f"file://{f}", dark, f"--window-size=1400,{h}", f"--screenshot={out}")
        print(out if os.path.exists(out) else f"MISSING {out}")

    try:
        have = [s for s in SECTIONS if s != "s-db" or d.get("db")]
        for s in have:
            shot("light-" + s[2:], s)
        for f in d["flows"]["list"]:
            shot("flow-" + f["id"], "s-flow", f["id"])
        first = d["flows"].get("default") or d["flows"]["list"][0]["id"]
        for s in [x for x in ("s-arch", "s-db") if x in have]:
            shot("dark-" + s[2:], s, dark=True)
        shot("dark-flow", "s-flow", first, dark=True)
        for s in [x for x in ("s-arch", "s-caps") if x in have]:
            shot("mobile-" + s[2:], s, mobile=True)
        shot("mobile-flow", "s-flow", first, mobile=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
