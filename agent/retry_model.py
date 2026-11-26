
import asyncio
import logging
import re
from typing import AsyncGenerator, ClassVar

from google.adk.models.lite_llm import LiteLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse


logger = logging.getLogger(__name__)


class RetryingLiteLlm(LiteLlm):
    """LiteLlm with controlled retries for rate-limit errors."""

    MAX_RETRIES: ClassVar[int] = 3
    RETRY_DELAY_SECONDS: ClassVar[int] = 20

    @staticmethod
    def is_rate_limit_error(error: Exception) -> bool:
        """Identify rate-limit errors."""

        if getattr(error, "status_code", None) == 429:
            return True

        error_type = type(error).__name__.lower()

        if "ratelimit" in error_type:
            return True

        message = str(error).lower()

        return (
            "429" in message
            or "rate limit" in message
            or "rate_limit" in message
        )

    @classmethod
    def get_retry_delay(cls, error: Exception) -> float:
        """Use Groq's suggested wait if it exceeds 20 seconds."""

        delays = [float(cls.RETRY_DELAY_SECONDS)]

        retry_after = getattr(error, "retry_after", None)

        try:
            if retry_after is not None:
                delays.append(float(retry_after))
        except (TypeError, ValueError):
            pass

        message = str(error)

        match = re.search(
            r"try again in\s+([\d.]+)\s*s",
            message,
            re.IGNORECASE,
        )

        if match:
            delays.append(float(match.group(1)))

        return max(delays)

    async def generate_content_async(
        self,
        llm_request: LlmRequest,
        stream: bool = False,
    ) -> AsyncGenerator[LlmResponse, None]:

        for attempt in range(self.MAX_RETRIES + 1):

            response_started = False

            try:
                async for response in super().generate_content_async(
                    llm_request,
                    stream=stream,
                ):
                    response_started = True
                    yield response

                return

            except Exception as error:

                # Never retry after a response has started.
                if response_started:
                    raise

                # Only retry rate-limit errors.
                if not self.is_rate_limit_error(error):
                    raise

                # Stop after the maximum number of retries.
                if attempt >= self.MAX_RETRIES:
                    raise

                delay = self.get_retry_delay(error)

                logger.warning(
                    "Groq rate limit reached. "
                    "Waiting %.1f seconds before retry %d of %d.",
                    delay,
                    attempt + 1,
                    self.MAX_RETRIES,
                )

                await asyncio.sleep(delay)
      
