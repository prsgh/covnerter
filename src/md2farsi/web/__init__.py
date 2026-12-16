"""لایهٔ وب FastAPI برای MVP ناشناس md2farsi."""

from .application import WEB_FEATURES, create_app

app = create_app()

__all__ = ["WEB_FEATURES", "app", "create_app"]
