"""Shared namespace for legacy plugin distributions."""

from pkgutil import extend_path as declare_namespace

__path__ = declare_namespace(__path__, __name__)
