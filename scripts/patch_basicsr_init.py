import sys
from pathlib import Path
init = Path(sys.prefix) / "Lib" / "site-packages" / "basicsr" / "__init__.py"
assert init.exists(), f"not found: {init}"
init.write_text(
    "# minimal package init (patched for inference-only use)\n"
    "from .version import __gitsha__, __version__\n",
    encoding="utf-8")
print("PATCHED:", init)
