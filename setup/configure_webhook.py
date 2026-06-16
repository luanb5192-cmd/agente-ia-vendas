#!/usr/bin/env python3
"""
configure_webhook.py — Registra webhook na Evolution API

Configura a Evolution API para enviar mensagens em tempo real para o webhook
local em vez de aguardar polling. Executar após connect_whatsapp.py.
"""

import json
import sys
import urllib.request
import urllib.error
from pathlib import Path


EVOLUTION_URL = "http://localhost:8080"
WEBHOOK_PORT = 8181
INSTANCE_NAME = "meu-agente"


def _get_api_key() -> str:
    """Lê apikey do .env gerado pelo install_evolution.py."""
    env_file = Path.home() / "meu-agente" / "evolution-api" / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.startswith("API_KEY="):
                return line.split("=", 1)[1].strip().strip('"')
    return "your-api-key"


def call_api(endpoint: str, method: str = "GET", data: dict = None) -> dict:
    url = f"{EVOLUTION_URL}{endpoint}"
    api_key = _get_api_key()
    headers = {
        "Content-Type": "application/json",
        "apikey": api_key,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode() if data else None,
        headers=headers,
        method=method
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}: {e.reason}"}
    except Exception as e:
        return {"error": str(e)}


def main():
    print("=" * 60)
    print("🔗 Configurando Webhook")
    print("=" * 60)

    webhook_url = f"http://localhost:{WEBHOOK_PORT}/webhook"

    print(f"\n1️⃣  Registrando webhook: {webhook_url}")

    result = call_api(
        f"/webhook/set/{INSTANCE_NAME}",
        method="POST",
        data={
            "url": webhook_url,
            "webhook_by_events": False,
            "webhook_base64": False,
            "events": ["MESSAGES_UPSERT"]
        }
    )

    if "error" in result:
        print(f"   ❌ Erro ao registrar webhook: {result['error']}")
        print("\n   Verifique se a Evolution API está rodando em localhost:8080")
        print("   e se a instância 'meu-agente' está conectada.\n")
        sys.exit(1)

    print("   ✅ Webhook registrado com sucesso!")

    print("\n2️⃣  Verificando configuração...")
    check = call_api(f"/webhook/find/{INSTANCE_NAME}")
    configured_url = check.get("url", "") or check.get("webhook", {}).get("url", "")

    if webhook_url in str(configured_url):
        print(f"   ✅ Confirmado: {configured_url}")
    else:
        print(f"   ⚠️  URL retornada: {configured_url}")
        print("   (Pode estar OK — a Evolution API v2 retorna estrutura diferente)")

    print("\n" + "=" * 60)
    print("✅ Webhook configurado!")
    print("=" * 60)
    print(f"\nAgora inicie o servidor webhook:")
    print(f"  python3 ~/meu-agente/webhook.py &")
    print(f"\nO agente responderá instantaneamente a cada mensagem.")
    print(f"Log em: ~/meu-agente/webhook.log\n")


if __name__ == "__main__":
    main()
