"""Shared namespace for the converter and separately installed plugins."""

# Keep this name for setuptools' legacy namespace-package validation while
# using the standard library rather than importing deprecated pkg_resources.
from pkgutil import extend_path as declare_namespace

__path__ = declare_namespace(__path__, __name__)
