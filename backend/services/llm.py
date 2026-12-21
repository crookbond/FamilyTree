"""
The AI model behind the "Ask or tell" box, from whichever provider backend/.env names.
Nothing else in the app talks to a provider: the assistant asks complete() for an answer.

    LLM_PROVIDER   anthropic (the default), or any OpenAI-compatible API:
                     openai | openrouter | gemini | mistral | groq | deepseek | ollama,
                     or 'compatible' with LLM_BASE_URL for anything else that speaks the
                     OpenAI chat-completions format (LM Studio, vLLM, Together, ...)
    LLM_MODEL      the model's name at that provider, e.g. claude-opus-5-5, gpt-5,
                   anthropic/claude-opus-5-5 (OpenRouter), gemini-2.5-pro, llama3.1
                   (ASSISTANT_MODEL is still read, for older .env files)
    LLM_API_KEY    the key for an OpenAI-compatible provider (OPENROUTER_API_KEY and
                   OPENAI_API_KEY also work). Anthropic uses ANTHROPIC_API_KEY or `ant auth login`.
    LLM_BASE_URL   only to override a provider's address (or for 'compatible')

complete() raises Unavailable(retry_in) when the provider can't be used right now, so callers
can fall back to the rule-based parser for a while.
"""
import json
import logging
import os
import threading
from dataclasses import dataclass
from typing import Optional

log = logging.getLogger(__name__)

OPENAI_COMPATIBLE = {
    'openai': 'https://api.openai.com/v1',
    'openrouter': 'https://openrouter.ai/api/v1',
    'gemini': 'https://generativelanguage.googleapis.com/v1beta/openai',
    'mistral': 'https://api.mistral.ai/v1',
    'groq': 'https://api.groq.com/openai/v1',
    'deepseek': 'https://api.deepseek.com/v1',
    'ollama': 'http://localhost:11434/v1',
    'compatible': None,
}
DEFAULT_MODEL = {'anthropic': 'claude-opus-5-5', 'openai': 'gpt-5', 'openrouter': 'anthropic/claude-opus-5-5',
                 'gemini': 'gemini-2.5-pro', 'mistral': 'mistral-large-latest', 'groq': 'llama-3.3-70b-versatile',
                 'deepseek': 'deepseek-chat', 'ollama': 'llama3.1'}
# Anthropic models that take server-side fallbacks when a safety check declines a request
ANTHROPIC_FALLBACK_MODELS = {'claude-fable-5-2', 'claude-fable-5-1', 'claude-opus-5-5', 'claude-opus-5',
                             'claude-sonnet-5-5'}


class Unavailable(Exception):
    """The provider can't answer now; try again in retry_in seconds."""
    def __init__(self, message: str, retry_in: int = 300):
        super().__init__(message)
        self.retry_in = retry_in


@dataclass
class Reply:
    text: str
    refused: bool = False  # the model declined to answer


def provider() -> str:
    return (os.environ.get('LLM_PROVIDER') or 'anthropic').strip().lower()


def model() -> str:
    return (os.environ.get('LLM_MODEL') or os.environ.get('ASSISTANT_MODEL')
            or DEFAULT_MODEL.get(provider(), '')).strip()


def describe() -> str:
    return f'{provider()} / {model()}'


# ---- Anthropic -----------------------------------------------------------------------
def _anthropic_credentials() -> bool:
    """An API key, a token, or a profile from `ant auth login` (never read here, only looked for)."""
    if os.environ.get('ANTHROPIC_API_KEY') or os.environ.get('ANTHROPIC_AUTH_TOKEN') or os.environ.get('ANTHROPIC_PROFILE'):
        return True
    home = os.path.expanduser('~')
    places = [os.environ.get('ANTHROPIC_CONFIG_DIR'), os.path.join(os.environ.get('XDG_CONFIG_HOME') or
              os.path.join(home, '.config'), 'anthropic'), os.path.join(os.environ.get('APPDATA', ''), 'anthropic')]
    return any(d and os.path.isdir(d) and os.listdir(d) for d in places)


class _Anthropic:
    def __init__(self):
        self._client, self._lock = None, threading.Lock()

    def ready(self) -> bool:
        return _anthropic_credentials()

    def _get(self):
        with self._lock:
            if self._client is None:
                try:
                    import anthropic
                    self._client = anthropic.Anthropic(max_retries=1, timeout=120.0)
                except Exception as e:  # no SDK or no credentials
                    raise Unavailable(f'{type(e).__name__}: {e}', 3600)
            return self._client

    def complete(self, system: str, user: str, schema: Optional[dict], effort: str, max_tokens: int) -> Reply:
        import anthropic
        client, name = self._get(), model()
        args = dict(model=name, max_tokens=max_tokens,
                    system=[{'type': 'text', 'text': system, 'cache_control': {'type': 'ephemeral'}}],
                    messages=[{'role': 'user', 'content': user}],
                    output_config={'effort': effort, **({'format': {'type': 'json_schema', 'schema': schema}}
                                                         if schema else {})})
        try:
            if name in ANTHROPIC_FALLBACK_MODELS:
                response = client.beta.messages.create(betas=['server-side-fallback-2026-07-01'],
                                                       fallbacks='default', **args)
            else:
                response = client.messages.create(**args)
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
            raise Unavailable(f'{type(e).__name__}: {e}', 3600)
        except (anthropic.APIConnectionError, anthropic.RateLimitError, anthropic.InternalServerError) as e:
            raise Unavailable(f'{type(e).__name__}: {e}', 60)
        except anthropic.APIStatusError as e:
            raise Unavailable(f'{type(e).__name__}: {e}', 300)
        except TypeError as e:  # credentials could not be resolved
            raise Unavailable(f'{type(e).__name__}: {e}', 3600)
        if response.stop_reason == 'refusal':
            return Reply('', refused=True)
        return Reply(next((b.text for b in response.content if getattr(b, 'type', '') == 'text'), ''))


# ---- OpenAI-compatible (OpenAI, OpenRouter, Gemini, Mistral, Groq, DeepSeek, Ollama, ...) ----
class _OpenAICompatible:
    def __init__(self, name: str):
        self.name = name

    def base_url(self) -> str:
        return (os.environ.get('LLM_BASE_URL') or OPENAI_COMPATIBLE.get(self.name) or '').rstrip('/')

    def key(self) -> str:
        return (os.environ.get('LLM_API_KEY') or (self.name == 'openrouter' and os.environ.get('OPENROUTER_API_KEY'))
                or (self.name == 'openai' and os.environ.get('OPENAI_API_KEY')) or '')

    def ready(self) -> bool:
        local = self.base_url().startswith(('http://localhost', 'http://127.0.0.1'))
        return bool(self.base_url() and model() and (self.key() or local))

    def complete(self, system: str, user: str, schema: Optional[dict], effort: str, max_tokens: int) -> Reply:
        import requests
        headers = {'Content-Type': 'application/json'}
        if self.key():
            headers['Authorization'] = f'Bearer {self.key()}'
        if self.name == 'openrouter':  # how OpenRouter names the app on its own dashboard
            headers.update({'X-Title': 'FamilyTree'})
        body = {'model': model(), 'max_tokens': max_tokens,
                'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}]}
        formats = [None]
        if schema:  # the schema itself where it is understood, else plain JSON with the schema in the prompt
            formats = [{'type': 'json_schema', 'json_schema': {'name': 'answer', 'schema': schema}},
                       {'type': 'json_object'}]
        for i, fmt in enumerate(formats):
            b = dict(body)
            if fmt:
                b['response_format'] = fmt
                if fmt['type'] == 'json_object':
                    b['messages'] = [{'role': 'system', 'content': system + '\n\nReply with one JSON object '
                                      'that follows this JSON Schema:\n' + json.dumps(schema)},
                                     body['messages'][1]]
            try:
                r = requests.post(f'{self.base_url()}/chat/completions', json=b, headers=headers, timeout=120)
            except requests.RequestException as e:
                raise Unavailable(f'{type(e).__name__}: {e}', 60)
            if r.status_code == 400 and i + 1 < len(formats):
                continue  # this model doesn't take that response format: try the next
            if r.status_code in (401, 403):
                raise Unavailable(f'HTTP {r.status_code}: {r.text[:200]}', 3600)
            if r.status_code == 429 or r.status_code >= 500:
                raise Unavailable(f'HTTP {r.status_code}: {r.text[:200]}', 60)
            if r.status_code != 200:
                raise Unavailable(f'HTTP {r.status_code}: {r.text[:200]}', 300)
            choice = (r.json().get('choices') or [{}])[0]
            msg = choice.get('message') or {}
            if msg.get('refusal') or choice.get('finish_reason') == 'content_filter':
                return Reply('', refused=True)
            return Reply(_strip_fences(msg.get('content') or ''))
        raise Unavailable('no response format was accepted', 300)


def _strip_fences(text: str) -> str:
    """Some models wrap JSON in ```json fences."""
    t = text.strip()
    if t.startswith('```'):
        t = t.split('\n', 1)[1] if '\n' in t else ''
        t = t.rsplit('```', 1)[0]
    return t.strip()


_providers = {}


def _current():
    name = provider()
    if name not in _providers:
        if name == 'anthropic':
            _providers[name] = _Anthropic()
        elif name in OPENAI_COMPATIBLE:
            _providers[name] = _OpenAICompatible(name)
        else:
            raise Unavailable(f"LLM_PROVIDER '{name}' is not one of: anthropic, {', '.join(OPENAI_COMPATIBLE)}", 3600)
    return _providers[name]


def ready() -> bool:
    """Set up enough to try (credentials present); says nothing about whether it will answer."""
    try:
        return _current().ready()
    except Unavailable:
        return False


def complete(system: str, user: str, schema: Optional[dict] = None, effort: str = 'low',
             max_tokens: int = 16000) -> Reply:
    """One answer. With a schema, the text is JSON that should follow it (callers still check it)."""
    return _current().complete(system, user, schema, effort, max_tokens)
