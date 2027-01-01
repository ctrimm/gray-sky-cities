#!/usr/bin/env python3
"""Retired: the /future/ Forecast Atlas merged into the main site.

The unified Noctilucent Atlas (observed record + TimesFM extrapolation,
dark design everywhere) is generated entirely by scripts/build_site.py,
which also emits meta-refresh redirects at the old /future/ URLs. This
stub delegates there so old invocations keep working. See DECISION_LOG.md
("Meld: one unified Noctilucent Atlas site").
"""
import pathlib
import runpy
import sys

if __name__ == "__main__":
    print("build_future.py is retired; running build_site.py "
          "(unified site + /future/ redirects).", file=sys.stderr)
    runpy.run_path(str(pathlib.Path(__file__).with_name("build_site.py")),
                   run_name="__main__")
