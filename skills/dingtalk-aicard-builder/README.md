# DingTalk AI Card Builder

Start with the [authoring workflow](SKILL.md) and [quick start](references/quickstart.md).
Use [templates](references/templates/README.md) or author a keyed layout and supply
your own data. Compile with `scripts/tree_aicard.py` and validate the exported A2UI
messages before handing them to your host.

Python 3.10+ and the dependencies in [requirements.txt](scripts/requirements.txt)
are required for compilation. The package works without DWS, Node.js or a browser.
Static validation does not verify rendering, interaction execution or delivery.
