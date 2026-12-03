#!/usr/bin/env python3
"""Compiles src/android with javac (against tiny Android stubs) and converts the app's classes to classes.dex."""
import os, pathlib, subprocess, tempfile, j2d
ROOT = pathlib.Path(__file__).resolve().parent.parent

def compile_java(out):
    env = {k: v for k, v in os.environ.items() if k not in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS")}
    files = sorted(str(p) for d in ("src/android", "tools/stubs") for p in (ROOT / d).rglob("*.java"))
    subprocess.run(["javac", "-nowarn", "-Xlint:-options", "--release", "8", "-g:none", "-XDstringConcat=inline", "-d", str(out)] + files, check=True, env=env)

def dex():
    with tempfile.TemporaryDirectory() as tmp:
        compile_java(pathlib.Path(tmp))
        return j2d.build_dex([p.read_bytes() for p in sorted(pathlib.Path(tmp, "com/godsownroads/bussim").glob("*.class"))])

if __name__ == "__main__":
    import sys
    pathlib.Path(sys.argv[1]).write_bytes(dex()); print(sys.argv[1], "written")
