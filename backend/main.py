"""Vercel FastAPI entrypoint when backend is the project root."""
import importlib.util
import os
import sys
from pathlib import Path

# Preserve the package name used by the local repository when this directory
# is deployed as the project root.
root = Path(__file__).resolve().parent
os.environ.setdefault("VERCEL", "1")
# The repository's mcp directory must not shadow the installed MCP SDK
# when Vercel runs with backend as its import root.
sys.path[:] = [path for path in sys.path if Path(path or ".").resolve() != root]
if "backend" not in sys.modules:
    spec = importlib.util.spec_from_file_location(
        "backend", root / "__init__.py", submodule_search_locations=[str(root)]
    )
    package = importlib.util.module_from_spec(spec)
    sys.modules["backend"] = package
    spec.loader.exec_module(package)

from backend.app.main import app
