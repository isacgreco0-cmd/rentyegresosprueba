"""
RENTY Beach — Bot de Telegram para carga de egresos
Recibe fotos de comprobantes y los procesa con Claude Vision
"""
import os
import json
import base64
import datetime
import requests
import anthropic
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    filters, ContextTypes, CallbackQueryHandler
)

# ── Variables de entorno ──────────────────────────────────────────────────────
TELEGRAM_TOKEN      = os.environ["TELEGRAM_TOKEN"]
ANTHROPIC_API_KEY   = os.environ["ANTHROPIC_API_KEY"]
GOOGLE_SHEET_ID     = os.environ["GOOGLE_SHEET_ID"]
GOOGLE_CREDS_JSON   = os.environ["GOOGLE_CREDS_JSON"]   # JSON string con credenciales
ALLOWED_USERS       = set(os.environ.get("ALLOWED_USERS", "").split(","))  # IDs separados por coma
REPORT_CHAT_ID      = os.environ["REPORT_CHAT_ID"]      # Chat donde van los reportes

# ── Categorías disponibles ─────────────────────────────────────────────────────
CATEGORIAS = [
    "Alimentos y bebidas",
    "Limpieza y mantenimiento",
    "Servicios (agua/luz/gas)",
    "Salarios",
    "Marketing y publicidad",
    "Equipamiento",
    "Transporte",
    "Impuestos y tasas",
    "Otros",
]

# ── Google Sheets ──────────────────────────────────────────────────────────────
def get_sheet():
    scope = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/drive",
    ]
    creds_dict = json.loads(GOOGLE_CREDS_JSON)
    creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
    client = gspread.authorize(creds)
    sheet = client.open_by_key(GOOGLE_SHEET_ID)
    try:
        ws = sheet.worksheet("Egresos")
    except gspread.WorksheetNotFound:
        ws = sheet.add_worksheet("Egresos", rows=1000, cols=10)
        ws.append_row([
            "Fecha", "Hora", "Monto (Gs)", "Categoría",
            "Descripción", "Responsable", "Método", "Observaciones"
        ])
    return ws


def guardar_egreso(fecha, hora, monto, categoria, descripcion, responsable, metodo, observaciones=""):
    ws = get_sheet()
    ws.append_row([fecha, hora, monto, categoria, descripcion, responsable, metodo, observaciones])


# ── Claude Vision — extrae datos del comprobante ───────────────────────────────
def analizar_imagen(image_bytes: bytes) -> dict:
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    b64 = base64.standard_b64encode(image_bytes).decode("utf-8")

    prompt = """Analizá esta imagen de un comprobante o factura de egreso.
Extraé ÚNICAMENTE la siguiente información en formato JSON:
{
  "monto": <número entero en guaraníes, sin puntos ni comas, null si no encontrás>,
  "descripcion": "<descripción breve del gasto en máximo 60 caracteres>",
  "fecha": "<fecha en formato DD/MM/YYYY si aparece, sino null>",
  "categoria_sugerida": "<una de: Alimentos y bebidas | Limpieza y mantenimiento | Servicios (agua/luz/gas) | Salarios | Marketing y publicidad | Equipamiento | Transporte | Impuestos y tasas | Otros>",
  "observaciones": "<cualquier dato relevante adicional, máximo 100 caracteres>"
}
Respondé SÓLO con el JSON, sin texto adicional."""

    response = client.messages.create(
        model="claude-opus-4-5",
        max_tokens=400,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
                {"type": "text", "text": prompt}
            ]
        }]
    )
    text = response.content[0].text.strip()
    # Limpiar posibles backticks
    text = text.replace("```json", "").replace("```", "").strip()
    return json.loads(text)


# ── Handlers del bot ───────────────────────────────────────────────────────────
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if ALLOWED_USERS and user_id not in ALLOWED_USERS:
        await update.message.reply_text("⛔ No tenés acceso a este bot.")
        return

    await update.message.reply_text(
        "👋 *Bot de Egresos — RENTY Beach*\n\n"
        "Podés:\n"
        "📸 *Enviar una foto* de cualquier comprobante/factura\n"
        "✏️ *Escribir* un egreso manual con /nuevo\n"
        "📊 Ver el *resumen del día* con /hoy\n\n"
        "Voy a leer el monto y los datos automáticamente.",
        parse_mode="Markdown"
    )


async def nuevo_manual(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if ALLOWED_USERS and user_id not in ALLOWED_USERS:
        return

    keyboard = [
        [InlineKeyboardButton(cat, callback_data=f"cat:{cat}")]
        for cat in CATEGORIAS
    ]
    await update.message.reply_text(
        "📋 *Nuevo egreso manual*\nElegí la categoría:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )


async def recibir_foto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if ALLOWED_USERS and user_id not in ALLOWED_USERS:
        await update.message.reply_text("⛔ No tenés acceso.")
        return

    msg = await update.message.reply_text("🔍 Analizando imagen con IA...")

    # Descargar foto
    photo = update.message.photo[-1]
    file = await context.bot.get_file(photo.file_id)
    image_bytes = await file.download_as_bytearray()

    try:
        datos = analizar_imagen(bytes(image_bytes))
    except Exception as e:
        await msg.edit_text(f"❌ No pude leer la imagen: {e}\nUsá /nuevo para cargar manualmente.")
        return

    # Guardar en contexto para confirmación
    now = datetime.datetime.now()
    context.user_data["pendiente"] = {
        "fecha": datos.get("fecha") or now.strftime("%d/%m/%Y"),
        "hora": now.strftime("%H:%M"),
        "monto": datos.get("monto") or 0,
        "descripcion": datos.get("descripcion", "Sin descripción"),
        "categoria": datos.get("categoria_sugerida", "Otros"),
        "responsable": update.effective_user.full_name,
        "metodo": "Foto (IA)",
        "observaciones": datos.get("observaciones", ""),
    }
    p = context.user_data["pendiente"]

    texto = (
        f"✅ *Imagen procesada*\n\n"
        f"📅 Fecha: `{p['fecha']}`\n"
        f"💰 Monto: `Gs. {p['monto']:,}`\n"
        f"🏷️ Categoría: `{p['categoria']}`\n"
        f"📝 Descripción: `{p['descripcion']}`\n"
        f"👤 Responsable: `{p['responsable']}`\n"
    )
    if p["observaciones"]:
        texto += f"💬 Obs: `{p['observaciones']}`\n"

    keyboard = [
        [
            InlineKeyboardButton("✅ Confirmar y guardar", callback_data="confirmar"),
            InlineKeyboardButton("✏️ Editar monto", callback_data="editar_monto"),
        ],
        [InlineKeyboardButton("❌ Cancelar", callback_data="cancelar")]
    ]
    await msg.edit_text(texto, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "confirmar":
        p = context.user_data.get("pendiente", {})
        if not p:
            await query.edit_message_text("❌ No hay egreso pendiente.")
            return
        try:
            guardar_egreso(**p)
            await query.edit_message_text(
                f"✅ *Egreso guardado correctamente*\n\n"
                f"💰 `Gs. {p['monto']:,}` — {p['descripcion']}",
                parse_mode="Markdown"
            )
        except Exception as e:
            await query.edit_message_text(f"❌ Error al guardar: {e}")
        context.user_data.pop("pendiente", None)

    elif data == "editar_monto":
        await query.edit_message_text(
            "✏️ Escribí el monto correcto en guaraníes (solo el número, ej: `150000`):",
            parse_mode="Markdown"
        )
        context.user_data["esperando"] = "monto"

    elif data == "cancelar":
        context.user_data.pop("pendiente", None)
        await query.edit_message_text("❌ Egreso cancelado.")

    elif data.startswith("cat:"):
        categoria = data[4:]
        context.user_data["pendiente_manual"] = {"categoria": categoria}
        await query.edit_message_text(
            f"Categoría: *{categoria}*\n\nEscribí el monto en guaraníes (solo número):",
            parse_mode="Markdown"
        )
        context.user_data["esperando"] = "monto_manual"


async def recibir_texto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if ALLOWED_USERS and user_id not in ALLOWED_USERS:
        return

    esperando = context.user_data.get("esperando")
    texto = update.message.text.strip()

    if esperando == "monto":
        try:
            monto = int(texto.replace(".", "").replace(",", "").replace(" ", ""))
            context.user_data["pendiente"]["monto"] = monto
            p = context.user_data["pendiente"]
            keyboard = [[InlineKeyboardButton("✅ Confirmar", callback_data="confirmar"),
                         InlineKeyboardButton("❌ Cancelar", callback_data="cancelar")]]
            await update.message.reply_text(
                f"Monto actualizado: `Gs. {monto:,}`\n\n¿Confirmás el egreso?\n"
                f"📝 {p['descripcion']} — {p['categoria']}",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
        except ValueError:
            await update.message.reply_text("❌ Ingresá solo el número, ej: `150000`", parse_mode="Markdown")
        context.user_data.pop("esperando", None)

    elif esperando == "monto_manual":
        try:
            monto = int(texto.replace(".", "").replace(",", "").replace(" ", ""))
            context.user_data["pendiente_manual"]["monto"] = monto
            context.user_data["esperando"] = "desc_manual"
            await update.message.reply_text("✏️ Escribí una descripción breve (ej: Salario Juan, Compra limpieza):")
        except ValueError:
            await update.message.reply_text("❌ Solo el número, ej: `350000`", parse_mode="Markdown")

    elif esperando == "desc_manual":
        context.user_data["pendiente_manual"]["descripcion"] = texto
        now = datetime.datetime.now()
        p = context.user_data["pendiente_manual"]
        p.update({
            "fecha": now.strftime("%d/%m/%Y"),
            "hora": now.strftime("%H:%M"),
            "responsable": update.effective_user.full_name,
            "metodo": "Manual",
            "observaciones": "",
        })
        context.user_data["pendiente"] = p
        context.user_data.pop("pendiente_manual", None)
        context.user_data.pop("esperando", None)

        keyboard = [[InlineKeyboardButton("✅ Confirmar", callback_data="confirmar"),
                     InlineKeyboardButton("❌ Cancelar", callback_data="cancelar")]]
        await update.message.reply_text(
            f"📋 *Confirmar egreso manual*\n\n"
            f"💰 Monto: `Gs. {p['monto']:,}`\n"
            f"🏷️ Categoría: `{p['categoria']}`\n"
            f"📝 Descripción: `{p['descripcion']}`\n"
            f"👤 Responsable: `{p['responsable']}`",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )


async def hoy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if ALLOWED_USERS and user_id not in ALLOWED_USERS:
        return
    from scripts.reportes import generar_reporte_diario
    texto = generar_reporte_diario()
    await update.message.reply_text(texto, parse_mode="Markdown")


# ── Main ───────────────────────────────────────────────────────────────────────
def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("nuevo", nuevo_manual))
    app.add_handler(CommandHandler("hoy", hoy))
    app.add_handler(MessageHandler(filters.PHOTO, recibir_foto))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_texto))
    app.add_handler(CallbackQueryHandler(callback_handler))
    print("Bot corriendo...")
    app.run_polling()


if __name__ == "__main__":
    main()
