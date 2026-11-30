"""Dezvoltare locală (laptop + VM-ul SQL Server de dezvoltare)."""

from .base import *  # noqa: F403
from .base import env_bool

DEBUG = env_bool("DEBUG", True)
