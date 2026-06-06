# 🏖️ RENTY Beach — Sistema de Egresos

Bot de Telegram + App Web para registrar egresos con lectura automática de comprobantes por IA.

---

## 🗂️ Estructura del proyecto

```
renty-egresos/
├── bot/
│   └── bot.py              ← Bot de Telegram (corre en servidor o Railway)
├── web/
│   └── app.py              ← App web para cargar desde el navegador
├── scripts/
│   └── reportes.py         ← Generador de reportes (lo ejecuta GitHub Actions)
├── .github/
│   └── workflows/
│       └── reportes.yml    ← Cron jobs automáticos
└── requirements.txt
```

---

## ⚙️ PASO 1 — Crear el Bot de Telegram

1. Abrí Telegram y buscá **@BotFather**
2. Escribí `/newbot` y seguí las instrucciones
3. Guardá el **token** que te da (ej: `123456789:ABCdef...`)
4. Para el `REPORT_CHAT_ID`:
   - Creá un grupo en Telegram donde van los reportes
   - Agregá el bot al grupo
   - Enviá un mensaje al grupo
   - Entrá a: `https://api.telegram.org/bot<TU_TOKEN>/getUpdates`
   - Buscá `"chat":{"id":` — ese número negativo es el `REPORT_CHAT_ID`
5. Para los `ALLOWED_USERS` (IDs de quiénes pueden usar el bot):
   - Buscá @userinfobot en Telegram, te dice tu ID
   - Pedile a cada encargado que haga lo mismo

---

## ⚙️ PASO 2 — Configurar Google Sheets

1. Creá una **Cuenta de Servicio** en Google Cloud:
   - Entrá a [console.cloud.google.com](https://console.cloud.google.com)
   - Nuevo proyecto → APIs & Services → Credentials
   - Create Credentials → Service Account
   - Descargá el archivo JSON de credenciales
2. Activá estas APIs:
   - Google Sheets API
   - Google Drive API
3. Creá una **planilla nueva** en Google Sheets
4. Copiá el ID de la URL: `docs.google.com/spreadsheets/d/**ID_ACÁ**/edit`
5. Compartí la planilla con el email de tu cuenta de servicio (el que aparece en el JSON)
6. El contenido del archivo JSON va como secret `GOOGLE_CREDS_JSON`

---

## ⚙️ PASO 3 — Subir a GitHub y configurar Secrets

1. Creá un repo nuevo en GitHub (puede ser privado)
2. Subí todos los archivos:
   ```bash
   git init
   git add .
   git commit -m "Sistema de egresos RENTY"
   git remote add origin https://github.com/TU_USUARIO/renty-egresos.git
   git push -u origin main
   ```
3. En GitHub → Settings → Secrets and variables → Actions → **New repository secret**:

   | Secret | Valor |
   |--------|-------|
   | `TELEGRAM_TOKEN` | Token de @BotFather |
   | `REPORT_CHAT_ID` | ID del grupo de reportes (número negativo) |
   | `ALLOWED_USERS` | IDs separados por coma: `123456,789012,345678` |
   | `ANTHROPIC_API_KEY` | Tu API key de Anthropic (console.anthropic.com) |
   | `GOOGLE_SHEET_ID` | ID de tu planilla de Google Sheets |
   | `GOOGLE_CREDS_JSON` | Todo el contenido del archivo JSON de credenciales |
   | `APP_PASSWORD` | Contraseña para la app web (ej: `renty2024`) |

---

## ⚙️ PASO 4 — Deployar el Bot de Telegram

### Opción A — Railway (recomendado, gratis hasta cierto límite)
1. Entrá a [railway.app](https://railway.app)
2. New Project → Deploy from GitHub Repo
3. Seleccioná tu repo
4. En Variables, agregá todos los secrets del paso 3
5. En el Procfile o Start Command: `python bot/bot.py`

### Opción B — VPS / servidor propio
```bash
pip install -r requirements.txt
# Exportar variables de entorno
export TELEGRAM_TOKEN="..."
export ANTHROPIC_API_KEY="..."
# etc.
python bot/bot.py
```

---

## ⚙️ PASO 5 — Deployar la App Web

### Opción A — Railway (recomendado)
- En Railway, creá otro servicio en el mismo proyecto
- Start Command: `python web/app.py`
- Agregá las mismas variables de entorno

### Opción B — Render
1. render.com → New Web Service
2. Conectá el repo
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `python web/app.py`

---

## 📊 Reportes automáticos

Los reportes se envían solos al grupo de Telegram:

| Reporte | Cuándo |
|---------|--------|
| **Diario** | Todos los días a las 23:59 (hora Paraguay) |
| **Semanal** | Domingos a las 22:00 |
| **Mensual** | Último día del mes a las 23:30 |

También podés dispararlo manualmente desde GitHub → Actions → Run workflow.

---

## 💬 Comandos del bot

| Comando | Acción |
|---------|--------|
| `/start` | Bienvenida e instrucciones |
| `/nuevo` | Cargar egreso manual (salario, servicios, etc.) |
| `/hoy` | Ver resumen del día ahora mismo |
| 📸 Foto | Enviar foto de comprobante para lectura automática |

---

## 🧩 Personalizar responsables

En `web/app.py`, línea ~35, editá la lista `RESPONSABLES`:
```python
RESPONSABLES = [
    "Isac Greco",
    "Nombre Encargado 1",
    "Nombre Encargado 2",
    ...
]
```

---

## 📋 Estructura de la planilla

La hoja "Egresos" se crea automáticamente con estas columnas:

| Fecha | Hora | Monto (Gs) | Categoría | Descripción | Responsable | Método | Observaciones |

---

> **RENTY Beach** — Sistema interno de gestión de egresos  
> Encarnación, Paraguay
