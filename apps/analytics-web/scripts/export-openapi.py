"""Export the current service contract without lifespan, database, or secrets."""
import json
import sys
from pathlib import Path
root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root / "services/news-analytics"))
from app.main import create_app
from app.config import Settings
from app.api.problems import ProblemBody
from app.schemas.queries import ArticleFilters, ArticlePage
from app.schemas.operations import OperationsFilters
app = create_app(Settings(database_url="postgresql+psycopg://schema@localhost/schema", session_secret="offline-schema-generation-placeholder-only"))
schema = app.openapi()
# Manual query parsing and exception handlers are not inferred by FastAPI.
# Include their authoritative Pydantic DTOs rather than duplicating them in TS.
for model in (ArticleFilters, ArticlePage, OperationsFilters, ProblemBody):
    document = model.model_json_schema(by_alias=True, ref_template="#/components/schemas/{model}")
    schema["components"]["schemas"].update(document.pop("$defs", {}))
    schema["components"]["schemas"][model.__name__] = document
print(json.dumps(schema, sort_keys=True, indent=2))
