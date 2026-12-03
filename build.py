#!/usr/bin/env python3
"""Joins the source modules into one self-contained dist/index.html."""
import pathlib
root = pathlib.Path(__file__).resolve().parent.parent
order = ["engine", "models", "buses", "physics", "geo", "world", "audio", "driving", "traffic", "passengers", "save", "lan", "game", "admin", "hudedit", "ui", "lanui", "minimap"]
js = "\n".join((root / "src" / f"{n}.js").read_text() for n in order)
html = (root / "src/index.html").read_text().replace("<!--SCRIPTS-->", "<script>\n" + js.replace("'use strict';\n", "") + "\n</script>")
html = html.replace("<!--LOGO-->", (root / "src/logo.svg").read_text().strip())
(root / "dist").mkdir(exist_ok=True)
(root / "dist/index.html").write_text(html)
print("dist/index.html", len(html.encode()), "bytes")
