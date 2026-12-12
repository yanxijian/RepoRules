#!/usr/bin/env python3
"""Heuristic detector for the one class of redundant include clang-tidy misses.

`clang-tidy --checks=misc-include-cleaner` flags a header only when none of its
symbols are referenced at all. It misses the common Qt case where a type is used
ONLY through a member pointer (e.g. `m_stack->setCurrentWidget(...)` needs
QStackedWidget) while the .cpp's own header already provides that type
transitively, so the .cpp's direct `#include <QStackedWidget>` is redundant.

This script approximates that case by checking, per Qt include in a .cpp:

  1. Is the Qt type referenced BY NAME in the .cpp body?
       - yes  -> directly used, keep.
       - no   -> fall through.
  2. Is the Qt type included (directly) by the transitive closure of the .cpp's
     own quoted `#include "..."` headers?
       - yes  -> "redundant" (transitively provided).
       - no   -> "review"   (used via member access but not obviously provided;
                              rebuild before removing).

It is a HEURISTIC, not a gate: `review` is expected to catch base types like
QWidget that arrive through Qt's own transitive includes (which step 2 does not
follow). Always rebuild + test after applying its output.

Usage:
  python find_transitive_includes.py <source-file...>
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

QT_INCLUDE = re.compile(r'#include\s*<Q([A-Za-z0-9_]+)>')
QUOTED_INCLUDE = re.compile(r'#include\s*"([^"]+)"')


def read_lines(path: pathlib.Path) -> list[str]:
    return path.read_bytes().decode("utf-8-sig").splitlines()


def split_includes_and_body(lines):
    quoted: list[str] = []
    angle: list[str] = []
    body: list[str] = []
    for ln in lines:
        mq = QUOTED_INCLUDE.match(ln.strip())
        if mq:
            quoted.append(mq.group(1))
            continue
        ma = QT_INCLUDE.match(ln.strip())
        if ma:
            angle.append(ma.group(1))
            continue
        if ln.strip().startswith("#"):
            continue
        body.append(ln)
    return quoted, angle, body


def body_text(body_lines) -> str:
    t = "\n".join(body_lines)
    t = re.sub(r'"[^"]*"', "", t)  # string literals
    t = re.sub(r"//[^\n]*", "", t)  # line comments
    t = re.sub(r"/\*.*?\*/", "", t, flags=re.S)  # block comments
    return t


def resolve_quoted(src: pathlib.Path, target: str) -> pathlib.Path | None:
    for d in (src.parent, src.parent.parent):
        c = d / target
        if c.is_file():
            return c
    return None


def provided_qt(src: pathlib.Path, seen: set[str] | None = None) -> set[str]:
    """Qt types directly included by the transitive closure of src's quoted headers."""
    if seen is None:
        seen = set()
    provided: set[str] = set()
    try:
        lines = read_lines(src)
    except (OSError, UnicodeDecodeError):
        return provided
    quoted, angle, _ = split_includes_and_body(lines)
    provided.update(angle)
    for q in quoted:
        h = resolve_quoted(src, q)
        if h is None or str(h) in seen:
            continue
        seen.add(str(h))
        provided |= provided_qt(h, seen)
    return provided


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", help=".cpp files to analyse")
    args = ap.parse_args()

    for f in args.files:
        p = pathlib.Path(f)
        if not p.is_file():
            print(f"skip (not found): {f}", file=sys.stderr)
            continue
        quoted, angle, body = split_includes_and_body(read_lines(p))
        text = body_text(body)
        provided = provided_qt(p)

        redundant: list[str] = []
        review: list[str] = []
        kept: list[str] = []
        for q in angle:
            if re.search(r"\bQ" + re.escape(q) + r"\b", text):
                kept.append("Q" + q)
            elif q in provided:
                redundant.append("Q" + q)
            else:
                review.append("Q" + q)

        print(f"== {p.name} ==")
        print(f"  keep     : {' '.join(kept) or '-'}")
        print(f"  redundant: {' '.join(redundant) or '-'}")
        print(f"  review   : {' '.join(review) or '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
