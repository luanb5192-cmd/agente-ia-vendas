"""
agent_core_template.py — Núcleo da lógica de IA (reutilizável para todos os módulos)

Use este template como base para criar:
  - ~/.meu-agente/agent.py (módulo WhatsApp)
  - FastAPI handler /chat (módulo Widget, v1.1+)

Substitua {{placeholders}} com dados do usuário durante setup.
"""

import json
import time
import urllib.request
import urllib.error

# Configurações ({{placeholders}} preenchidos durante setup)
AI_PROVIDER = "{{AI_PROVIDER}}"          # "openai" | "gemini" | "anthropic"
AI_MODEL = "{{AI_MODEL}}"                # gpt-5.4-mini | gemini-2.5-flash | claude-opus-4-6
AI_API_KEY = "{{AI_API_KEY}}"            # Sua chave de API

CHECKOUT_LINK = "{{CHECKOUT_LINK}}"      # Link de compra
SYSTEM_PROMPT = """{{SYSTEM_PROMPT}}"""  # Prompt BANT gerado automaticamente

# Constantes
SESSION_TTL = 1800  # 30 minutos

CLASSIFICATION_SYSTEM = (
    'Você é um classificador de intenção de compra. Analise a conversa e responda APENAS '
    'com JSON: {"intent": "buy|explore|negative", "confidence": 0.0-1.0}. Sem explicações.'
)

_rate_limit: dict = {}

OWNER_PHONE = "{{OWNER_PHONE}}"          # Seu número para alertas de lead quente

AI_FALLBACK_PROVIDERS = "{{AI_FALLBACK_PROVIDERS}}"  # ex: "gemini,anthropic"
OPENAI_API_KEY = "{{OPENAI_API_KEY}}"
GEMINI_API_KEY = "{{GEMINI_API_KEY}}"
ANTHROPIC_API_KEY = "{{ANTHROPIC_API_KEY}}"

COMPRESSION_PROMPT = (
    "Resuma essa conversa de vendas em 3 frases preservando: necessidade do lead, "
    "objeções levantadas e estágio no funil BANT. Seja conciso."
)


def call_with_retry(fn, *args, max_attempts=3, base_delay=1):
    """Backoff exponencial: 0s, 1s, 2s entre tentativas. Retry apenas em 429 e 5xx."""
    for attempt in range(max_attempts):
        try:
            return fn(*args)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                print(f"[ERRO AUTH] {e.code}: {e.reason} — sem retry")
                return None
            if attempt < max_attempts - 1:
                delay = base_delay * (2 ** attempt)
                print(f"[RETRY {attempt + 1}/{max_attempts}] erro {e.code}, aguardando {delay}s")
                time.sleep(delay)
            else:
                print(f"[RETRY ESGOTADO] após {max_attempts} tentativas: {e.code} {e.reason}")
                return None
        except Exception as e:
            print(f"[ERRO] {e}")
            return None
    return None


def check_rate_limit(phone: str, max_calls: int = 10, window: int = 300) -> bool:
    """Controla chamadas de IA por número. Retorna False se limite atingido."""
    now = time.time()
    calls = [ts for ts in _rate_limit.get(phone, []) if now - ts < window]
    if len(calls) >= max_calls:
        print(f"[RATE LIMIT] {phone}: {len(calls)} chamadas em {window}s")
        return False
    calls.append(now)
    _rate_limit[phone] = calls
    return True


def _get_provider_key(provider: str):
    """Retorna API key do provider de fallback ou None se não configurada."""
    keys = {"openai": OPENAI_API_KEY, "gemini": GEMINI_API_KEY, "anthropic": ANTHROPIC_API_KEY}
    key = keys.get(provider, "")
    if not key or key.startswith("{{"):
        return None
    return key


def compress_context(messages: list) -> list:
    """
    Comprime histórico longo: sumariza messages[:-10] se len > 20.
    Fallback para messages[-20:] se sumarização falhar.
    """
    if len(messages) <= 20:
        return messages

    old_messages = messages[:-10]
    recent_messages = messages[-10:]

    try:
        conversa = "\n".join([f"{m['role']}: {m['content']}" for m in old_messages])
        summary = call_ai(
            [{"role": "user", "content": f"{COMPRESSION_PROMPT}\n\n{conversa}"}],
            max_tokens=150,
        )
        if summary:
            return [{"role": "system", "content": f"[Resumo da conversa anterior] {summary}"}] + recent_messages
    except Exception as e:
        print(f"[AVISO] Compressão falhou: {e}")

    return messages[-20:]


def call_ai(messages: list, max_tokens: int = 512) -> str:
    """
    Chama IA baseado no provider configurado.

    Args:
        messages: Lista de mensagens [{"role": "user", "content": "..."}, ...]
        max_tokens: Máximo de tokens na resposta

    Returns:
        String com resposta da IA
    """

    messages = compress_context(messages)

    # Construir lista de providers: primário + fallbacks sem duplicatas
    fallbacks_str = "" if AI_FALLBACK_PROVIDERS.startswith("{{") else AI_FALLBACK_PROVIDERS
    fallbacks = [p.strip() for p in fallbacks_str.split(",") if p.strip()]
    providers_to_try = [AI_PROVIDER] + [p for p in fallbacks if p != AI_PROVIDER]

    for provider in providers_to_try:
        key = AI_API_KEY if provider == AI_PROVIDER else _get_provider_key(provider)
        if not key or key.startswith("{{"):
            continue

        if provider != AI_PROVIDER:
            print(f"[FALLBACK] Tentando {provider} após falha em {AI_PROVIDER}")

        result = call_with_retry(_call_provider_once, provider, key, messages, max_tokens)
        if result is not None:
            return result

    return None


def _call_openai_once(messages: list, max_tokens: int) -> str:
    """Executa uma tentativa de chamada à OpenAI. Propaga HTTPError para retry."""
    url = "https://api.openai.com/v1/chat/completions"
    data = {
        "model": AI_MODEL,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + messages,
        "max_completion_tokens": max_tokens,  # NÃO usar max_tokens com gpt-5.4-mini!
        "temperature": 0.7
    }
    headers = {
        "Authorization": f"Bearer {AI_API_KEY}",
        "Content-Type": "application/json"
    }
    req = urllib.request.Request(
        url, data=json.dumps(data).encode(), headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=15) as response:
        result = json.loads(response.read())
        return result["choices"][0]["message"]["content"]


def call_openai(messages: list, max_tokens: int) -> str:
    """Chama OpenAI API (gpt-5.4-mini) com retry automático."""
    return call_with_retry(_call_openai_once, messages, max_tokens)


def _call_gemini_once(messages: list, max_tokens: int) -> str:
    """Executa uma tentativa de chamada ao Gemini. Propaga HTTPError para retry."""
    url = f"https://generativelanguage.googleapis.com/v1beta/openai/chat/completions?key={AI_API_KEY}"
    data = {
        "model": AI_MODEL,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + messages,
        "max_completion_tokens": max_tokens,
        "temperature": 0.7
    }
    headers = {"Content-Type": "application/json"}
    req = urllib.request.Request(
        url, data=json.dumps(data).encode(), headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=15) as response:
        result = json.loads(response.read())
        return result["choices"][0]["message"]["content"]


def call_gemini(messages: list, max_tokens: int) -> str:
    """Chama Google Gemini com retry automático."""
    return call_with_retry(_call_gemini_once, messages, max_tokens)


def _call_anthropic_once(messages: list, max_tokens: int) -> str:
    """Executa uma tentativa de chamada à Anthropic. Propaga HTTPError para retry."""
    url = "https://api.anthropic.com/v1/messages"
    data = {
        "model": AI_MODEL,
        "max_tokens": max_tokens,
        "system": SYSTEM_PROMPT,
        "messages": messages
    }
    headers = {
        "x-api-key": AI_API_KEY,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json"
    }
    req = urllib.request.Request(
        url, data=json.dumps(data).encode(), headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=15) as response:
        result = json.loads(response.read())
        return result["content"][0]["text"]


def call_anthropic(messages: list, max_tokens: int) -> str:
    """Chama Anthropic Claude com retry automático."""
    return call_with_retry(_call_anthropic_once, messages, max_tokens)


def _call_provider_once(provider: str, api_key: str, messages: list, max_tokens: int) -> str:
    """Executa chamada a qualquer provider com key explícita. Usado pela fallback chain."""
    if provider == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        data = {
            "model": AI_MODEL,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + messages,
            "max_completion_tokens": max_tokens,
            "temperature": 0.7,
        }
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        req = urllib.request.Request(url, data=json.dumps(data).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())["choices"][0]["message"]["content"]
    elif provider == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/openai/chat/completions?key={api_key}"
        data = {
            "model": AI_MODEL,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + messages,
            "max_completion_tokens": max_tokens,
            "temperature": 0.7,
        }
        headers = {"Content-Type": "application/json"}
        req = urllib.request.Request(url, data=json.dumps(data).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())["choices"][0]["message"]["content"]
    elif provider == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        data = {
            "model": AI_MODEL,
            "max_tokens": max_tokens,
            "system": SYSTEM_PROMPT,
            "messages": messages,
        }
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"}
        req = urllib.request.Request(url, data=json.dumps(data).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())["content"][0]["text"]
    else:
        raise ValueError(f"Provider desconhecido: {provider}")


def _call_classify_once(messages: list) -> str:
    """Chama a IA com CLASSIFICATION_SYSTEM (sem o SYSTEM_PROMPT do produto)."""
    if AI_PROVIDER == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        data = {
            "model": AI_MODEL,
            "messages": [{"role": "system", "content": CLASSIFICATION_SYSTEM}] + messages,
            "max_completion_tokens": 50,
            "temperature": 0.1,
        }
        headers = {"Authorization": f"Bearer {AI_API_KEY}", "Content-Type": "application/json"}
        req = urllib.request.Request(url, data=json.dumps(data).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())["choices"][0]["message"]["content"]
    elif AI_PROVIDER == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/openai/chat/completions?key={AI_API_KEY}"
        data = {
            "model": AI_MODEL,
            "messages": [{"role": "system", "content": CLASSIFICATION_SYSTEM}] + messages,
            "max_completion_tokens": 50,
            "temperature": 0.1,
        }
        headers = {"Content-Type": "application/json"}
        req = urllib.request.Request(url, data=json.dumps(data).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())["choices"][0]["message"]["content"]
    elif AI_PROVIDER == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        data = {
            "model": AI_MODEL,
            "max_tokens": 50,
            "system": CLASSIFICATION_SYSTEM,
            "messages": messages,
        }
        headers = {"x-api-key": AI_API_KEY, "anthropic-version": "2023-06-01", "Content-Type": "application/json"}
        req = urllib.request.Request(url, data=json.dumps(data).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())["content"][0]["text"]
    else:
        raise ValueError(f"Provider desconhecido: {AI_PROVIDER}")


def classify_purchase_intent(messages: list) -> dict:
    """
    Classifica intenção de compra via IA em chamada separada (não polui histórico).

    Returns:
        {"intent": "buy|explore|negative", "confidence": 0.0-1.0}
        Fallback para keywords se IA indisponível.
    """
    try:
        conversa = "\n".join([f"{m['role']}: {m['content']}" for m in messages[-10:]])
        result = call_with_retry(
            _call_classify_once,
            [{"role": "user", "content": f"Conversa:\n{conversa}"}]
        )
        if result is None:
            raise ValueError("IA indisponível")
        data = json.loads(result.strip())
        return {
            "intent": data.get("intent", "explore"),
            "confidence": float(data.get("confidence", 0.0)),
        }
    except Exception:
        last_text = messages[-1]["content"] if messages else ""
        is_buy = is_purchase_intent(last_text, messages)
        return {"intent": "buy" if is_buy else "explore", "confidence": 0.5}


def is_purchase_intent(message: str, conversation: list = None) -> bool:
    """
    Detecta se o lead tem intenção de compra baseado em keywords e contexto.

    Heurísticas:
    - Palavras-chave: "quero", "comprar", "quanto custa", "como funciona"
    - Respostas positivas após BANT
    - Múltiplas mensagens indicam interesse
    """
    if not message:
        return False

    message_lower = message.lower()
    purchase_keywords = ["quero", "compra", "valor", "preço", "quanto", "custa", "funciona", "começar", "iniciar"]

    # Verificar keywords
    if any(kw in message_lower for kw in purchase_keywords):
        return True

    # Verificar histórico (se 3+ mensagens, pode ter intenção)
    if conversation and len(conversation) >= 3:
        # Se ainda enviou mais de 2 mensagens, provavelmente está interessado
        return True

    return False


def format_checkout_message() -> str:
    """Formata mensagem com link de checkout."""
    return f"""Perfeito! Passei tudo aqui. Deixa eu enviar nosso checkout pra você:

{CHECKOUT_LINK}

Qualquer dúvida depois da compra, eu fico por aqui! 💪"""
