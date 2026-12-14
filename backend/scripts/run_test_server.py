"""Local E2E test server runner (migrates, reseeds SQLite, mocks placeholder Gemini LLM, runs uvicorn)."""

import json
from pathlib import Path
import sys
from types import SimpleNamespace

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from alembic import command
from alembic.config import Config
import uvicorn

from app.config import settings

E2E_DATABASE_PATH = BACKEND_DIR / "local_e2e.db"
settings.DATABASE_URL = f"sqlite+pysqlite:///{E2E_DATABASE_PATH.as_posix()}"
settings.JWT_SECRET = "e2e-test-only-secret-key-with-at-least-32-characters"

from app.database import SessionLocal
from app.services import billing_analyst, requirements_agent
from scripts.reseed import reseed


class _E2EBillingLLM:
    def invoke(self, messages) -> SimpleNamespace:
        sys_text = str(messages[0].content)
        if "planner" in sys_text:
            return SimpleNamespace(
                content=json.dumps(
                    {
                        "tool_calls": [
                            {"tool": "get_invoices", "args": {"client_id": 1}},
                            {
                                "tool": "compare_months",
                                "args": {
                                    "client_id": 1,
                                    "month_a": "2026-09",
                                    "month_b": "2026-10",
                                },
                            },
                        ]
                    }
                )
            )
        if "enough_data" in sys_text:
            return SimpleNamespace(content=json.dumps({"enough_data": True}))
        return SimpleNamespace(
            content="Festive demand increased Prudent Clothing orders from 4,500 to 6,050."
        )


class _E2ERequirementsLLM:
    def invoke(self, messages) -> SimpleNamespace:
        sys_text = str(messages[0].content)
        if "convert plain English" in sys_text:
            return SimpleNamespace(
                content=json.dumps(
                    {
                        "title": "Automated GST Reconciliation",
                        "description": "Reconcile monthly GST invoices automatically.",
                    }
                )
            )
        if "Critique" in sys_text:
            return SimpleNamespace(
                content=json.dumps({"needs_revision": False, "critique_notes": "Good"})
            )
        return SimpleNamespace(
            content=json.dumps(
                {
                    "title": "Automated GST Reconciliation",
                    "description": "Reconcile monthly GST invoices automatically.",
                }
            )
        )


def main() -> None:
    E2E_DATABASE_PATH.unlink(missing_ok=True)

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", settings.DATABASE_URL)
    command.upgrade(alembic_cfg, "head")

    with SessionLocal() as session:
        reseed(session)

    billing_analyst.build_default_llm = lambda: _E2EBillingLLM()
    requirements_agent.build_default_llm = lambda: _E2ERequirementsLLM()

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
