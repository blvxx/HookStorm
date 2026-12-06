"""Load the static browser console from the installed package resource."""

from importlib.resources import files

_INDEX_HTML = files("hookstorm").joinpath("web", "index.html").read_text(encoding="utf-8")
