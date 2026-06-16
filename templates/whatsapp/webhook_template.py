#!/usr/bin/env python3
"""
webhook_template.py — Servidor webhook para Evolution API (substitui watcher)

Escuta na porta 8181. A Evolution API envia mensagens em tempo real via POST.
Resposta instantânea ao lead — sem polling de 3s.

Execução:
  python3 webhook.py                    ← roda indefinidamente
  python3 webhook.py &                  ← roda em background
  launchctl load ~/Library/LaunchAgents/com.meuagente.watcher.plist  ← auto-start macOS
  systemctl start agente-vendas         ← auto-start Linux
"""

import json
import logging
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(Path.home() / "meu-agente" / "webhook.log")
    ]
)
logger = logging.getLogger(__name__)

# Carregar agente e funções do watcher
sys.path.insert(0, str(Path(__file__).parent))
from agent import handle_message
from watcher import extract_message_data, send_whatsapp, evolution_request, check_whatsapp_connection, reconnect_whatsapp

# ── Configuração (preenchida pelo setup) ──────────────────────────────────────
EVOLUTION_URL = "http://localhost:8080"
EVOLUTION_API_KEY = "{{EVOLUTION_API_KEY}}"
INSTANCE_NAME = "meu-agente"
WEBHOOK_PORT = 8181


# ── Handler HTTP ──────────────────────────────────────────────────────────────

class WebhookHandler(BaseHTTPRequestHandler):

    def do_POST(self):
        """Recebe evento da Evolution API e processa mensagem."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length)
            body = json.loads(raw) if raw else {}

            # Evolution API envia: {"event": "messages.upsert", "data": {...}}
            # Ou direto o objeto de mensagem em alguns eventos
            data = body.get("data", body)

            msg_data = extract_message_data(data)

            if msg_data and msg_data.get("phone") and msg_data.get("text"):
                phone = msg_data["phone"]
                name = msg_data["name"]
                text = msg_data["text"]

                logger.info(f"📩 {name} ({phone}): {text[:60]}")

                try:
                    response = handle_message(phone, name, text)
                    if response:
                        send_whatsapp(phone, response)
                    else:
                        logger.debug("⏭️  Não é trigger ou IA indisponível — ignorado")
                except Exception as e:
                    logger.error(f"Erro ao processar mensagem: {e}\n{traceback.format_exc()}")
            else:
                logger.debug(f"Evento ignorado: {body.get('event', 'desconhecido')}")

        except Exception as e:
            logger.error(f"Erro no webhook handler: {e}")
        finally:
            # Sempre responder 200 OK — Evolution API espera confirmação
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"ok"}')

    def log_message(self, format, *args):
        """Redireciona logs do HTTPServer para o logger configurado."""
        logger.debug(f"{self.address_string()} — {format % args}")


# ── Health check periódico ────────────────────────────────────────────────────

_health_consecutive_failures = 0


def _periodic_health_check():
    global _health_consecutive_failures
    try:
        if not check_whatsapp_connection():
            logger.warning("⚠️ WhatsApp desconectado (webhook). Tentando reconectar...")
            if reconnect_whatsapp():
                _health_consecutive_failures = 0
            else:
                _health_consecutive_failures += 1
                if _health_consecutive_failures >= 3:
                    logger.critical(
                        "[CRÍTICO] WhatsApp desconectado após 3 tentativas — requer intervenção manual"
                    )
                    _health_consecutive_failures = 0
        else:
            _health_consecutive_failures = 0
    except Exception as e:
        logger.error(f"Erro no health check: {e}")
    finally:
        # Reagendar — usa novo Timer para não acumular timers duplicados
        threading.Timer(3600, _periodic_health_check).start()


def _schedule_health_check():
    """Inicia health check periódico (1h) em thread separada."""
    threading.Timer(3600, _periodic_health_check).start()
    logger.info("Health check agendado (a cada 1h)")


# ── Inicialização ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    server = HTTPServer(("0.0.0.0", WEBHOOK_PORT), WebhookHandler)
    logger.info(f"🔗 Webhook rodando em http://localhost:{WEBHOOK_PORT}/webhook")
    logger.info("Aguardando eventos da Evolution API...")
    _schedule_health_check()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("⏹️  Webhook encerrado")
        server.server_close()
