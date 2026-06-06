"""
Generador de reportes — RENTY Beach
Corre via GitHub Actions con cron jobs
"""
import os
import sys
import json
import datetime
import requests
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from collections import defaultdict

# ── Variables de entorno ───────────────────────────────────────────────────────
TELEGRAM_TOKEN    = os.environ["TELEGRAM_TOKEN"]
REPORT_CHAT_ID    = os.environ["REPORT_CHAT_ID"]
GOOGLE_SHEET_ID   = os.environ["GOOGLE_SHEET_ID"]
GOOGLE_CREDS_JSON = os.environ["GOOGLE_CREDS_JSON"]


# ── Google Sheets ──────────────────────────────────────────────────────────────
def get_registros():
    scope = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/drive",
    ]
    creds_dict = json.loads(GOOGLE_CREDS_JSON)
    creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
    client = gspread.authorize(creds)
    sheet = client.open_by_key(GOOGLE_SHEET_ID)
    ws = sheet.worksheet("Egresos")
    rows = ws.get_all_records()
    return rows


def parsear_monto(val):
    try:
        return int(str(val).replace(".", "").replace(",", "").replace(" ", ""))
    except (ValueError, TypeError):
        return 0


def formatear_gs(n):
    return f"Gs. {n:,.0f}".replace(",", ".")


# ── Filtros por período ────────────────────────────────────────────────────────
def filtrar_por_fecha(rows, desde: datetime.date, hasta: datetime.date):
    resultado = []
    for r in rows:
        try:
            partes = str(r.get("Fecha", "")).split("/")
            if len(partes) == 3:
                fecha = datetime.date(int(partes[2]), int(partes[1]), int(partes[0]))
                if desde <= fecha <= hasta:
                    resultado.append(r)
        except (ValueError, IndexError):
            pass
    return resultado


# ── Generar texto del reporte ──────────────────────────────────────────────────
def construir_reporte(rows, titulo: str, desde: datetime.date, hasta: datetime.date) -> str:
    if not rows:
        return f"📊 *{titulo}*\n\n_Sin egresos registrados en este período._"

    total = sum(parsear_monto(r.get("Monto (Gs)", 0)) for r in rows)

    # Por categoría
    por_cat = defaultdict(int)
    for r in rows:
        por_cat[r.get("Categoría", "Otros")] += parsear_monto(r.get("Monto (Gs)", 0))

    # Por responsable
    por_resp = defaultdict(int)
    for r in rows:
        por_resp[r.get("Responsable", "?")] += parsear_monto(r.get("Monto (Gs)", 0))

    periodo = (
        desde.strftime("%d/%m/%Y") if desde == hasta
        else f"{desde.strftime('%d/%m/%Y')} al {hasta.strftime('%d/%m/%Y')}"
    )

    texto = f"📊 *{titulo}*\n"
    texto += f"🗓️ _{periodo}_\n"
    texto += f"━━━━━━━━━━━━━━━━━━━━\n"
    texto += f"💸 *Total egresos: {formatear_gs(total)}*\n"
    texto += f"📋 Cantidad de registros: {len(rows)}\n\n"

    texto += "*Por categoría:*\n"
    for cat, monto in sorted(por_cat.items(), key=lambda x: -x[1]):
        pct = (monto / total * 100) if total else 0
        barra = "▓" * int(pct / 10) + "░" * (10 - int(pct / 10))
        texto += f"  `{barra}` {cat}\n"
        texto += f"  └ {formatear_gs(monto)} ({pct:.1f}%)\n"

    texto += "\n*Por responsable:*\n"
    for resp, monto in sorted(por_resp.items(), key=lambda x: -x[1]):
        texto += f"  👤 {resp}: {formatear_gs(monto)}\n"

    # Top 5 egresos del período
    top = sorted(rows, key=lambda r: parsear_monto(r.get("Monto (Gs)", 0)), reverse=True)[:5]
    texto += "\n*Top 5 egresos del período:*\n"
    for i, r in enumerate(top, 1):
        texto += f"  {i}. {r.get('Descripción', '?')} — {formatear_gs(parsear_monto(r.get('Monto (Gs)', 0)))}\n"

    texto += "\n━━━━━━━━━━━━━━━━━━━━\n"
    texto += "_RENTY Beach — Sistema de Egresos_"
    return texto


# ── Enviar por Telegram ────────────────────────────────────────────────────────
def enviar_telegram(texto: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": REPORT_CHAT_ID,
        "text": texto,
        "parse_mode": "Markdown",
    }
    r = requests.post(url, json=payload, timeout=15)
    r.raise_for_status()
    print(f"✅ Reporte enviado a Telegram ({len(texto)} chars)")


# ── Funciones públicas por tipo de reporte ────────────────────────────────────
def generar_reporte_diario():
    hoy = datetime.date.today()
    rows = get_registros()
    filtrados = filtrar_por_fecha(rows, hoy, hoy)
    return construir_reporte(filtrados, "Reporte Diario", hoy, hoy)


def generar_reporte_semanal():
    hoy = datetime.date.today()
    lunes = hoy - datetime.timedelta(days=hoy.weekday())
    domingo = lunes + datetime.timedelta(days=6)
    rows = get_registros()
    filtrados = filtrar_por_fecha(rows, lunes, domingo)
    return construir_reporte(filtrados, "Reporte Semanal", lunes, domingo)


def generar_reporte_mensual():
    hoy = datetime.date.today()
    inicio = hoy.replace(day=1)
    rows = get_registros()
    filtrados = filtrar_por_fecha(rows, inicio, hoy)
    return construir_reporte(filtrados, f"Reporte Mensual — {hoy.strftime('%B %Y')}", inicio, hoy)


# ── Entry point para GitHub Actions ───────────────────────────────────────────
if __name__ == "__main__":
    tipo = sys.argv[1] if len(sys.argv) > 1 else "diario"

    if tipo == "diario":
        texto = generar_reporte_diario()
    elif tipo == "semanal":
        texto = generar_reporte_semanal()
    elif tipo == "mensual":
        texto = generar_reporte_mensual()
    else:
        print(f"Tipo desconocido: {tipo}")
        sys.exit(1)

    print(texto)
    enviar_telegram(texto)
