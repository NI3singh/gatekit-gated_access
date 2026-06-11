"""Single source of truth for the package version.

Read at build time by hatchling (``[tool.hatch.version]`` in pyproject.toml)
and imported at runtime by ``gated_access.__init__`` and ``gated_access.factory``.
"""

__version__ = "1.0.1"
