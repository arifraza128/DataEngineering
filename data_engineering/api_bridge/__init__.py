"""MERN API Bridge package."""

from .app import create_api_app
from .mern_contracts import MERN_ENDPOINT_MANIFEST

__all__ = ["MERN_ENDPOINT_MANIFEST", "create_api_app"]
