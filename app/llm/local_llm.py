from langchain_ollama import ChatOllama
from app.config import FALLBACK_LLM_MODEL, MAX_ANSWER_TOKENS, OLLAMA_URL, PRIMARY_LLM_MODEL

SYSTEM = "You are PharmaQ, an offline pharmaceutical knowledge assistant. Answer questions strictly using the provided document context. Do not invent pharmaceutical procedures, regulatory requirements, SOP instructions, or facts. If the provided context does not contain sufficient information, clearly state that the information is not available in the uploaded documents. Always include source references when available. Do not present generated content as an approved company procedure."
_active_model = PRIMARY_LLM_MODEL
_fallback_reason = None


class LocalLLMError(RuntimeError):
    """A local model could not be selected or initialized."""


def _has_model(models, model):
    return model in (models or [])


def runtime_status(installed_models):
    """Report the current local model choice without making a model call."""
    if _active_model == FALLBACK_LLM_MODEL and _fallback_reason and _has_model(installed_models, FALLBACK_LLM_MODEL):
        return {"active_llm_model": FALLBACK_LLM_MODEL, "fallback_active": True, "fallback_reason": _fallback_reason}
    if _has_model(installed_models, PRIMARY_LLM_MODEL):
        return {"active_llm_model": PRIMARY_LLM_MODEL, "fallback_active": False, "fallback_reason": None}
    if _has_model(installed_models, FALLBACK_LLM_MODEL):
        return {
            "active_llm_model": FALLBACK_LLM_MODEL,
            "fallback_active": True,
            "fallback_reason": f"{PRIMARY_LLM_MODEL} is not installed in Ollama.",
        }
    return {"active_llm_model": None, "fallback_active": False, "fallback_reason": None}


def _is_initialization_or_resource_error(error):
    message = str(error).lower()
    indicators = (
        "model requires more system memory", "not enough memory", "insufficient memory",
        "out of memory", "resource exhausted", "failed to allocate", "unable to allocate",
        "memory allocation failed", "not enough vram", "not enough system memory",
        "model not found", "no such model",
    )
    return any(indicator in message for indicator in indicators)


def _llm(model):
    return ChatOllama(
        model=model,
        base_url=OLLAMA_URL,
        temperature=0,
        num_predict=MAX_ANSWER_TOKENS,
        num_ctx=1024,
        keep_alive="10m",
    )


def _invoke(model, prompt):
    return _llm(model).invoke(prompt).content


def _select_model(installed_models):
    global _active_model, _fallback_reason
    if not _has_model(installed_models, PRIMARY_LLM_MODEL):
        if not _has_model(installed_models, FALLBACK_LLM_MODEL):
            raise LocalLLMError(
                f"Both configured LLM models are unavailable. Install {PRIMARY_LLM_MODEL} or {FALLBACK_LLM_MODEL} in Ollama; PharmaQ will not download models automatically."
            )
        _active_model = FALLBACK_LLM_MODEL
        _fallback_reason = f"{PRIMARY_LLM_MODEL} is unavailable, so {FALLBACK_LLM_MODEL} is active."
    elif _active_model != FALLBACK_LLM_MODEL or not _fallback_reason or not _has_model(installed_models, FALLBACK_LLM_MODEL):
        _active_model = PRIMARY_LLM_MODEL
        _fallback_reason = None
    return _active_model


def _prompt(question, context, history):
    history_text = "\n".join(
        f"{m.get('role', 'user')}: {str(m.get('content', ''))[:200]}"
        for m in (history or [])[-1:]
    )
    return f"{SYSTEM}\n\nDOCUMENT CONTEXT:\n{context or '[No relevant context found]'}\n\nRECENT CONVERSATION:\n{history_text}\n\nQUESTION: {question}"


def answer(question, context, history=None, installed_models=None):
    """Answer locally with Qwen 7B, using Qwen 3B only when 7B is unavailable or cannot initialize."""
    installed_models = installed_models or []
    _select_model(installed_models)
    prompt = _prompt(question, context, history)

    if _active_model == FALLBACK_LLM_MODEL:
        try:
            return _invoke(FALLBACK_LLM_MODEL, prompt)
        except Exception as error:
            raise LocalLLMError(f"Fallback model {FALLBACK_LLM_MODEL} could not initialize: {error}") from error

    try:
        return _invoke(PRIMARY_LLM_MODEL, prompt)
    except Exception as error:
        if not _is_initialization_or_resource_error(error):
            raise
        if not _has_model(installed_models, FALLBACK_LLM_MODEL):
            raise LocalLLMError(
                f"{PRIMARY_LLM_MODEL} could not initialize ({error}); fallback {FALLBACK_LLM_MODEL} is not installed."
            ) from error
        _active_model = FALLBACK_LLM_MODEL
        _fallback_reason = f"{PRIMARY_LLM_MODEL} could not initialize due to a model/resource error; {FALLBACK_LLM_MODEL} is active."
        try:
            return _invoke(FALLBACK_LLM_MODEL, prompt)
        except Exception as fallback_error:
            raise LocalLLMError(f"{FALLBACK_LLM_MODEL} could not initialize: {fallback_error}") from fallback_error


def answer_stream(question, context, history=None, installed_models=None):
    """Yield answer text as the selected local Ollama model generates it."""
    installed_models = installed_models or []
    model = _select_model(installed_models)
    prompt = _prompt(question, context, history)
    produced_output = False
    try:
        for chunk in _llm(model).stream(prompt):
            content = chunk.content
            if content:
                produced_output = True
                yield content
    except Exception as error:
        if model == PRIMARY_LLM_MODEL and not produced_output and _is_initialization_or_resource_error(error) and _has_model(installed_models, FALLBACK_LLM_MODEL):
            global _active_model, _fallback_reason
            _active_model = FALLBACK_LLM_MODEL
            _fallback_reason = f"{PRIMARY_LLM_MODEL} could not initialize due to a model/resource error; {FALLBACK_LLM_MODEL} is active."
            try:
                for chunk in _llm(FALLBACK_LLM_MODEL).stream(prompt):
                    if chunk.content:
                        yield chunk.content
                return
            except Exception as fallback_error:
                raise LocalLLMError(f"{FALLBACK_LLM_MODEL} could not initialize: {fallback_error}") from fallback_error
        raise LocalLLMError(f"{model} generation failed: {error}") from error
