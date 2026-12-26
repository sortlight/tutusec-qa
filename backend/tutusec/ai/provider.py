"""One small interface over the two supported providers. Keys are read by the SDKs from the server environment only."""
import os

from pydantic import BaseModel, ValidationError

from ..config import get_settings

DEFAULT_MODEL = {"anthropic": "claude-opus-5-6"}
KEY = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}


class AIError(RuntimeError):
    """Safe to show to the user."""


def status() -> dict:
    s = get_settings()
    if s.ai_provider == "none":
        return {"available": False, "provider": None, "model": None, "reason": "No AI provider is set. Set TUTUSEC_AI_PROVIDER and an API key on the server."}
    model = s.ai_model or DEFAULT_MODEL.get(s.ai_provider)
    reason = None
    if not os.environ.get(KEY[s.ai_provider]):
        reason = f"{KEY[s.ai_provider]} is not set on the server"
    elif not model:
        reason = "TUTUSEC_AI_MODEL must name an OpenAI model"
    return {"available": reason is None, "provider": s.ai_provider, "model": model, "reason": reason}


def ask[T: BaseModel](system: str, prompt: str, schema: type[T]) -> tuple[T, str]:
    """Return a validated answer and the model that produced it."""
    st = status()
    if not st["available"]:
        raise AIError(st["reason"])
    try:
        return (_anthropic if st["provider"] == "anthropic" else _openai)(system, prompt, schema, st["model"])
    except ValidationError as e:
        raise AIError("The AI provider returned an incomplete answer. Try again.") from e


def _anthropic(system, prompt, schema, model):
    import anthropic

    s = get_settings()
    client = anthropic.Anthropic(timeout=s.ai_timeout_seconds, max_retries=1)
    try:
        # Security findings can trip a safety classifier; "default" lets the API retry on a fallback model.
        r = client.beta.messages.parse(
            model=model, max_tokens=16000, system=system, messages=[{"role": "user", "content": prompt}], output_format=schema,
            output_config={"effort": s.ai_effort}, betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    except anthropic.AuthenticationError as e:
        raise AIError("The AI provider rejected the API key") from e
    except anthropic.RateLimitError as e:
        raise AIError("The AI provider's rate limit was reached. Try again shortly.") from e
    except anthropic.APIStatusError as e:
        raise AIError(f"The AI provider returned an error (status {e.status_code})") from e
    except anthropic.APIConnectionError as e:
        raise AIError("The AI provider could not be reached") from e
    if r.stop_reason == "refusal":
        raise AIError("The AI provider declined to analyse this finding. The scanner's own guidance still applies.")
    if r.stop_reason != "end_turn" or r.parsed_output is None:
        raise AIError("The AI provider returned an incomplete answer. Try again.")
    return r.parsed_output, r.model


def _openai(system, prompt, schema, model):
    import openai

    client = openai.OpenAI(timeout=get_settings().ai_timeout_seconds, max_retries=1)
    try:
        r = client.chat.completions.parse(model=model, response_format=schema, messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}])
    except openai.AuthenticationError as e:
        raise AIError("The AI provider rejected the API key") from e
    except openai.RateLimitError as e:
        raise AIError("The AI provider's rate limit was reached. Try again shortly.") from e
    except openai.APIStatusError as e:
        raise AIError(f"The AI provider returned an error (status {e.status_code})") from e
    except (openai.APIConnectionError, openai.LengthFinishReasonError, openai.ContentFilterFinishReasonError) as e:
        raise AIError("The AI provider did not return a usable answer") from e
    msg = r.choices[0].message
    if msg.refusal or msg.parsed is None:
        raise AIError("The AI provider declined to analyse this finding. The scanner's own guidance still applies.")
    return msg.parsed, r.model
