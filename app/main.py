from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import APP_DIR, Settings, load_settings
from app.database.session import initialize, open_engine
from app.routes.pages import router
from app.routes.academy import router as academy_router
from app.routes.story import router as story_router
from app.routes.evaluation import router as evaluation_router
from app.routes.vocabulary import router as vocabulary_router
from app.services.language_evaluator import MockLanguageEvaluator, OpenAILanguageEvaluator
from app.services.npc import MockNPCProvider
from app.services.openai_npc import OpenAINPCProvider


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        config = settings or load_settings()
        engine = open_engine(config.database_path)
        provider = OpenAINPCProvider(config) if config.llm_provider == "openai" else MockNPCProvider()
        try:
            evaluator = (OpenAILanguageEvaluator(config) if config.evaluator_provider == "openai"
                         else MockLanguageEvaluator())
            application.state.evaluator = evaluator
            initialize(engine)
            application.state.engine = engine
            application.state.settings = config
            application.state.npc = provider
            yield
        finally:
            if isinstance(getattr(application.state, "evaluator", None), OpenAILanguageEvaluator):
                application.state.evaluator.close()
            if isinstance(provider, OpenAINPCProvider):
                provider.close()
            engine.dispose()

    application = FastAPI(title="English Underworld", lifespan=lifespan)
    application.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
    application.include_router(router)
    application.include_router(academy_router)
    application.include_router(story_router)
    application.include_router(evaluation_router)
    application.include_router(vocabulary_router)
    return application


app = create_app()

