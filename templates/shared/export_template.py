#!/usr/bin/env python3
"""
export_template.py — Exporta leads para CSV

Salva todos os leads em ~/meu-agente/leads-export-YYYY-MM-DD.csv
Execução: python3 export.py
"""

import csv
import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path.home() / "meu-agente" / "dados.sqlite"


def export_leads():
    if not DB_PATH.exists():
        print("❌ Banco de dados não encontrado. Inicie o agente primeiro.")
        return

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute(
        "SELECT phone, name, email, source, first_msg, sent_checkout, checkout_sent_at, created_at, updated_at "
        "FROM leads ORDER BY created_at DESC"
    )
    rows = cursor.fetchall()
    conn.close()

    if not rows:
        print("ℹ️  Nenhum lead encontrado para exportar.")
        return

    today = datetime.now().strftime("%Y-%m-%d")
    output_path = Path.home() / "meu-agente" / f"leads-export-{today}.csv"

    fieldnames = ["phone", "name", "email", "source", "first_msg", "sent_checkout", "checkout_sent_at", "created_at", "updated_at"]

    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(dict(row))

    print(f"✅ {len(rows)} leads exportados para:")
    print(f"   {output_path}")


if __name__ == "__main__":
    export_leads()
