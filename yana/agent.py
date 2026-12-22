from typing import Optional


class AIProvider:
    """Switchable Anthropic and Google Gemini provider."""

    def __init__(self, provider: str, api_key: str = "", model: str = "") -> None:
        self.provider = provider
        self.api_key = api_key
        self.model = model

    def is_available(self) -> bool:
        return bool(self.api_key) and self.provider in {"anthropic", "gemini", "google"}

    async def chat(self, message: str, history: Optional[list[dict]] = None) -> str:
        if not self.is_available():
            return "The AI model is not configured yet. Task commands are ready to use."

        try:
            if self.provider == "anthropic":
                import anthropic

                client = anthropic.AsyncAnthropic(api_key=self.api_key)
                response = await client.messages.create(
                    model=self.model,
                    max_tokens=300,
                    messages=[{"role": "user", "content": message}],
                )
                return "".join(
                    block.text for block in response.content if hasattr(block, "text")
                )

            from google import genai

            client = genai.Client(api_key=self.api_key)
            response = await client.aio.models.generate_content(
                model=self.model,
                contents=message,
            )
            return response.text or "Gemini returned an empty response."
        except Exception as exc:
            return f"AI provider error: {exc.__class__.__name__}. Please try again."

