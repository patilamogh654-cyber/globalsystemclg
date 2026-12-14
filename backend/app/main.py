from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Rule: All configuration must come from app.config.settings; never read os.environ directly.
from app.config import settings
from app.routes.auth import router as auth_router
from app.routes.billing import router as billing_router
from app.routes.clients import router as clients_router
from app.routes.dashboard import router as dashboard_router
from app.routes.employees import router as employees_router
from app.routes.health import router as health_router
from app.routes.projects import router as projects_router
from app.routes.requirements import router as requirements_router

app = FastAPI(title="Backend API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(employees_router)
app.include_router(clients_router)
app.include_router(projects_router)
app.include_router(requirements_router)
app.include_router(billing_router)
app.include_router(dashboard_router)
