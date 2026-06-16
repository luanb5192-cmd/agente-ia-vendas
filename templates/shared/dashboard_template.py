#!/usr/bin/env python3
"""
dashboard_template.py — Dashboard de leads do Agente IA de Vendas

Servidor HTTP na porta 8182 com HTML inline (sem dependências extras).
Execução: python3 dashboard.py
Acesso:   http://localhost:8182
"""

import sqlite3
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from datetime import datetime

DB_PATH = Path.home() / "meu-agente" / "dados.sqlite"
DASHBOARD_PORT = 8182

HTML_TEMPLATE = """<!DOCTYPE html>
<html><head><title>Dashboard Agente IA</title>
<meta charset="utf-8">
<style>
  body{{font-family:sans-serif;max-width:900px;margin:40px auto;padding:0 20px;color:#333}}
  h1{{color:#444}} h2{{margin-top:30px;color:#555}}
  .stats{{display:flex;flex-wrap:wrap;gap:15px;margin:20px 0}}
  .stat{{padding:20px 25px;background:#f5f5f5;border-radius:10px;text-align:center;min-width:140px}}
  .stat h2{{margin:0 0 5px;font-size:2em;color:#2c7be5}}
  .stat p{{margin:0;color:#666;font-size:.9em}}
  table{{width:100%;border-collapse:collapse;margin-top:10px}}
  th{{background:#2c7be5;color:#fff;padding:10px;text-align:left}}
  td{{border-bottom:1px solid #eee;padding:9px 10px}}
  tr:hover td{{background:#f0f7ff}}
  .ok{{color:green;font-weight:bold}} .pend{{color:#999}}
  footer{{margin-top:30px;font-size:.8em;color:#aaa}}
</style>
</head><body>
<h1>🤖 Agente IA de Vendas</h1>
<p>Atualizado em: {updated_at}</p>
<div class="stats">
  <div class="stat"><h2>{total_leads}</h2><p>Total de Leads</p></div>
  <div class="stat"><h2>{checkout_sent}</h2><p>Checkouts Enviados</p></div>
  <div class="stat"><h2>{conversion_rate}</h2><p>Taxa de Conversão</p></div>
  <div class="stat"><h2>{leads_today}</h2><p>Leads Hoje</p></div>
</div>
<h2>Últimas 10 Conversas</h2>
<table>
  <tr><th>Telefone</th><th>Nome</th><th>Checkout</th><th>Data</th></tr>
  {rows}
</table>
<footer>Dashboard gerado por dashboard.py — porta {port}</footer>
</body></html>"""


def _get_dashboard_data():
    if not DB_PATH.exists():
        return None, []

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) as total FROM leads")
    total_leads = cursor.fetchone()["total"]

    cursor.execute("SELECT COUNT(*) as sent FROM leads WHERE sent_checkout = 1")
    checkout_sent = cursor.fetchone()["sent"]

    cursor.execute("SELECT COUNT(*) as today FROM leads WHERE created_at > datetime('now', '-1 day')")
    leads_today = cursor.fetchone()["today"]

    conversion_rate = f"{(checkout_sent / total_leads * 100):.1f}%" if total_leads > 0 else "0%"

    cursor.execute(
        "SELECT phone, name, sent_checkout, created_at FROM leads ORDER BY created_at DESC LIMIT 10"
    )
    recent = cursor.fetchall()
    conn.close()

    stats = {
        "total_leads": total_leads,
        "checkout_sent": checkout_sent,
        "conversion_rate": conversion_rate,
        "leads_today": leads_today,
    }
    return stats, recent


class DashboardHandler(BaseHTTPRequestHandler):

    def do_GET(self):
        stats, recent = _get_dashboard_data()

        if stats is None:
            body = b"<h1>Banco de dados nao encontrado. Inicie o agente primeiro.</h1>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
            return

        rows = ""
        for r in recent:
            checkout_badge = '<span class="ok">✅</span>' if r["sent_checkout"] else '<span class="pend">—</span>'
            rows += f"<tr><td>{r['phone']}</td><td>{r['name'] or '—'}</td><td>{checkout_badge}</td><td>{r['created_at'][:16]}</td></tr>"

        html = HTML_TEMPLATE.format(
            updated_at=datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            port=DASHBOARD_PORT,
            rows=rows,
            **stats,
        )

        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass  # silenciar logs do servidor HTTP


if __name__ == "__main__":
    server = HTTPServer(("0.0.0.0", DASHBOARD_PORT), DashboardHandler)
    print(f"📊 Dashboard rodando em http://localhost:{DASHBOARD_PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Dashboard encerrado")
        server.server_close()
