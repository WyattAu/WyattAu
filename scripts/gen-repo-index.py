#!/usr/bin/env python3
"""Sync the profile README's repository index with the live GitHub listing.

The README's curated sections are the snapshot of 2026-10-23; repos added
since are appended to the marker-delimited sync block below them, and the
snapshot line's count note is refreshed. The curated sections are never
re-editorialized: a repo already mentioned anywhere in the README is not
re-listed, so moving an entry into a curated section only means deleting it
from the sync block on the next run.

Usage:
    gen-repo-index.py --check   # list what is missing, exit 1 if any
    gen-repo-index.py --write   # refresh the sync block in README.md

Needs: `gh` (authenticated) on PATH.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

OWNER = "WyattAu"
README = Path(__file__).resolve().parent.parent / "README.md"
START = "<!-- index-sync:start -->"
END = "<!-- index-sync:end -->"


def list_repos() -> list[dict]:
    out = subprocess.run(
        ["gh", "repo", "list", OWNER, "--limit", "1000",
         "--json", "name,description,isPrivate,isFork,isArchived,url"],
        capture_output=True, text=True, check=True,
    ).stdout
    return json.loads(out)


def crate_for(name: str) -> str | None:
    """The crates.io page for the crate a repo publishes, if it exists.

    A repo publishes a crate of the same name in the common case; a 404
    from the crates.io API means it does not, so no crate link is made.
    """
    import urllib.error
    import urllib.request
    req = urllib.request.Request(
        f"https://crates.io/api/v1/crates/{name}",
        headers={"User-Agent": "estate-index-sync"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as fh:
            data = json.loads(fh.read())
        return data["crate"]["name"]
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, KeyError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = ap.parse_args()

    readme = README.read_text(encoding="utf-8")
    # Everything outside the sync block counts as "already mentioned".
    block_start = readme.find(START)
    block_end = readme.find(END)
    if block_start != -1 and block_end != -1:
        outside = readme[:block_start] + readme[block_end + len(END):]
    else:
        outside = readme

    repos = list_repos()
    public = sorted((r for r in repos if not r["isPrivate"]), key=lambda r: r["name"].lower())
    missing = [r for r in public if f"/{r['name']}](" not in outside and f"[{r['name']}](" not in outside]
    # the owner is never an index entry
    missing = [r for r in missing if r["name"] != OWNER]

    if args.check:
        for r in missing:
            print(r["name"])
        print(f"{len(missing)} of {len(public)} public repos missing from the index", file=sys.stderr)
        return 1 if missing else 0

    lines = [START,
             f"<!-- {len(public)} public repositories; this block lists the "
             f"{len(missing)} added after the curated snapshot, newest sync first. "
             f"Regenerate with scripts/gen-repo-index.py --write -->", ""]
    if missing:
        lines.append("## Added since the snapshot")
        lines.append("")
        for r in missing:
            entry = f"- [{r['name']}]({r['url']})"
            crate = crate_for(r["name"])
            if crate:
                entry += f" ([crate](https://crates.io/crates/{crate}))"
            desc = (r["description"] or "").strip()
            if desc:
                entry += f": {desc}"
            if r["isFork"]:
                entry += " (fork)"
            if r["isArchived"]:
                entry += " (archived)"
            lines.append(entry)
    else:
        lines.append("All public repositories are listed in the snapshot above.")
    lines += ["", END]

    block = "\n".join(lines)
    if block_start != -1 and block_end != -1:
        new = readme[:block_start] + block + readme[block_end + len(END):]
    else:
        new = readme.rstrip("\n") + "\n\n" + block + "\n"
    README.write_text(new, encoding="utf-8")
    print(f"wrote {len(missing)} entries into the sync block", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
