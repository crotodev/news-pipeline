"""Explicitly register projection and access mappings for Alembic tooling."""
from app.models.articles import metadata
from app.models import access

__all__ = ["metadata", "access"]
