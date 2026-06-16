#!/usr/bin/env python3
"""
followup_template.py — Follow-up automático 24h após checkout sem resposta

Consulta leads que receberam checkout entre 24h e 48h atrás e não responderam.
Execução (one-shot, não daemon): python3 followup.py
Agendar via cron: 0 9 * * * python3 ~/meu-agente/followup.py
"""

import json
import sqlite3
import sys
import urllib.request
import urllib.error
from pathlib import Path

# ── Configuração (preenchida pelo setup) ──────────────────────────────────────
EVOLUTION_URL = "http://localhost:8080"
EVOLUTION_API_KEY = "{{EVOLUTION_API_KEY}}"
INSTANCE_NAME = "meu-agente"
FOLLOWUP_MESSAGE = "{{FOLLOWUP_MESSAGE}}"

DB_PATH = Path.home() / "meu-agente" / "dados.sqlite"


def _send_whatsapp(phone: str, message: str) -> bool:
    url = f"{EVOLUTION_URL}/message/sendText/{INSTANCE_NAME}"
    headers = {"apikey": EVOLUTION_API_KEY, "Content-Type": "application/json"}
    data = json.dumps({"number": phone, "text": message}).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read())
            return bool(result.get("key") or result.get("id"))
    except Exception as e:
        print(f"[ERRO] Falha ao enviar para {phone}: {e}")
        return False


def run_followup():
    if not DB_PATH.exists():
        print("❌ Banco de dados não encontrado.")
        sys.exit(1)

    if not FOLLOWUP_MESSAGE or FOLLOWUP_MESSAGE.startswith("{{"):
        print("❌ FOLLOWUP_MESSAGE não configurado no .env")
        sys.exit(1)

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Leads com checkout entre 24h e 48h atrás sem mensagem posterior do usuário
    cursor.execute("""
        SELECT l.id, l.phone, l.name, l.checkout_sent_at
        FROM leads l
        WHERE l.sent_checkout = 1
        AND l.checkout_sent_at BETWEEN datetime('now', '-48 hours') AND datetime('now', '-24 hours')
        AND NOT EXISTS (
            SELECT 1 FROM messages m
            WHERE m.lead_id = l.id
            AND m.role = 'user'
            AND m.ts > strftime('%s', l.checkout_sent_at)
        )
    """)
    leads = cursor.fetchall()
    conn.close()

    if not leads:
        print("ℹ️  Nenhum lead elegível para follow-up.")
        return

    print(f"📬 {len(leads)} lead(s) para follow-up:")
    sent = 0
    for lead in leads:
        phone = lead["phone"]
        name = lead["name"] or "Lead"
        print(f"  → {name} ({phone})...", end=" ")
        if _send_whatsapp(phone, FOLLOWUP_MESSAGE):
            print("✅ enviado")
            sent += 1
        else:
            print("❌ falhou")

    print(f"\nFollow-up concluído: {sent}/{len(leads)} enviados.")


if __name__ == "__main__":
    run_followup()
