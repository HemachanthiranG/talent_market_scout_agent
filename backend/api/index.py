"""Vercel Python entrypoint. Deploy this backend directory as its own Vercel project."""

from app.main import app

__all__ = ["app"]
