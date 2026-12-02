from fastapi import HTTPException
from openai import (APIConnectionError, APIError, APIStatusError, APITimeoutError, AuthenticationError,
                    NotFoundError, OpenAI, PermissionDeniedError, RateLimitError)
from pydantic import ValidationError


class StructuredAI:
    def __init__(self, key, timeout, client=None):
        self.client = client
        if client is None and key and key.get_secret_value().strip():
            self.client = OpenAI(api_key=key.get_secret_value(), base_url="https://api.openai.com/v1",
                                 max_retries=0, timeout=timeout)

    def close(self):
        if self.client is not None:
            self.client.close()

    def parse(self, model, instructions, messages, schema, budget):
        if self.client is None:
            raise HTTPException(503, "Задайте OPENAI_API_KEY на сервере и перезапустите приложение.")
        try:
            response = self.client.responses.parse(model=model, instructions=instructions, input=messages,
                                                   text_format=schema, max_output_tokens=budget, store=False)
            if response.status != "completed" or response.error:
                raise HTTPException(502, "OpenAI не завершил ответ. Можно повторить запрос.")
            parts = [part for item in response.output if item.type == "message" for part in item.content]
            if any(part.type == "refusal" for part in parts):
                raise HTTPException(422, "OpenAI отклонил запрос.")
            if len(parts) != 1 or response.output_parsed is None:
                raise HTTPException(502, "OpenAI вернул неполный ответ.")
            return response.output_parsed
        except (AuthenticationError, PermissionDeniedError, NotFoundError):
            raise HTTPException(503, "Проверьте ключ, модель и доступ проекта OpenAI.") from None
        except RateLimitError as exc:
            exhausted = exc.code in ("insufficient_quota", "billing_hard_limit_reached")
            detail = "Проверьте баланс OpenAI." if exhausted else "Достигнут лимит OpenAI. Попробуйте позже."
            raise HTTPException(429, detail) from None
        except APITimeoutError:
            raise HTTPException(504, "OpenAI не успел ответить. Можно повторить запрос.") from None
        except APIConnectionError:
            raise HTTPException(503, "Нет соединения с OpenAI. Попробуйте позже.") from None
        except APIStatusError as exc:
            detail = "Проверьте модель и поддержку Structured Outputs." if exc.status_code < 500 else "Попробуйте позже."
            raise HTTPException(502, "Ошибка OpenAI. " + detail) from None
        except (APIError, ValidationError, ValueError, TypeError, AttributeError):
            raise HTTPException(502, "OpenAI вернул некорректный ответ.") from None
