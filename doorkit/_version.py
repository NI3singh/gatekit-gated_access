"""Single source of truth for the package version.

Read at build time by hatchling (``[tool.hatch.version]`` in pyproject.toml)
and imported at runtime by ``doorkit.__init__`` and ``doorkit.factory``.
"""

__version__ = "1.0.0"
