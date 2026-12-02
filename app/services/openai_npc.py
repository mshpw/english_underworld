from openai import OpenAI

from app.config import Settings
from app.schemas.story import LiveNPCResult
from app.services.npc import NPCContext
from app.services.npc_context import INSTRUCTIONS, build_input
from app.services.structured_ai import StructuredAI


class OpenAINPCProvider(StructuredAI):
    def __init__(self, settings: Settings, client: OpenAI | None = None):
        super().__init__(settings.openai_api_key, settings.llm_timeout, client)
        self.settings = settings

    def respond(self, message: str, context: NPCContext) -> LiveNPCResult:
        return self.parse(self.settings.openai_model, INSTRUCTIONS, build_input(message, context),
                          LiveNPCResult, self.settings.llm_max_output_tokens)

