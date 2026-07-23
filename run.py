import uvicorn

from app.config import get_settings
from app.security import require_local_host


if __name__ == "__main__":
    settings = get_settings()
    require_local_host(settings.safe_host())
    uvicorn.run(
        "app.main:app",
        host=settings.safe_host(),
        port=settings.app_port,
        reload=settings.app_debug,
    )
