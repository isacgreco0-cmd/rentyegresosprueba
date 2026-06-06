"""
App web — RENTY Beach — Carga de egresos
Flask app simple deployable en cualquier servidor o Railway/Render
"""
import os
import json
import base64
import datetime
import requests
import anthropic
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from flask import Flask, render_template_string, request, jsonify, redirect, url_for, session

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", "renty-secret-2024")

ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
GOOGLE_SHEET_ID   = os.environ["GOOGLE_SHEET_ID"]
GOOGLE_CREDS_JSON = os.environ["GOOGLE_CREDS_JSON"]
APP_PASSWORD      = os.environ.get("APP_PASSWORD", "renty2024")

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

RESPONSABLES = [
    "Isac Greco",
    "Encargado 1",
    "Encargado 2",
    "Encargado 3",
    "Encargado 4",
]


def get_sheet():
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    creds = ServiceAccountCredentials.from_json_keyfile_dict(json.loads(GOOGLE_CREDS_JSON), scope)
    client = gspread.authorize(creds)
    sheet = client.open_by_key(GOOGLE_SHEET_ID)
    try:
        ws = sheet.worksheet("Egresos")
    except gspread.WorksheetNotFound:
        ws = sheet.add_worksheet("Egresos", rows=1000, cols=10)
        ws.append_row(["Fecha", "Hora", "Monto (Gs)", "Categoría", "Descripción", "Responsable", "Método", "Observaciones"])
    return ws


def analizar_imagen(image_b64: str, media_type: str = "image/jpeg") -> dict:
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    prompt = """Analizá esta imagen de un comprobante. Respondé SÓLO con JSON:
{
  "monto": <número entero en guaraníes o null>,
  "descripcion": "<descripción en max 60 chars>",
  "fecha": "<DD/MM/YYYY o null>",
  "categoria_sugerida": "<Alimentos y bebidas|Limpieza y mantenimiento|Servicios (agua/luz/gas)|Salarios|Marketing y publicidad|Equipamiento|Transporte|Impuestos y tasas|Otros>",
  "observaciones": "<datos adicionales, max 100 chars>"
}"""
    response = client.messages.create(
        model="claude-opus-4-5",
        max_tokens=400,
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": image_b64}},
            {"type": "text", "text": prompt}
        ]}]
    )
    text = response.content[0].text.strip().replace("```json", "").replace("```", "").strip()
    return json.loads(text)


HTML = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>RENTY Beach — Egresos</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
         background: #0d1b2a; color: #e8e0d0; min-height: 100vh; }
  .header { background: #1a2f45; border-bottom: 2px solid #c8a84b;
            padding: 16px 20px; display: flex; align-items: center; gap: 12px; }
  .header h1 { font-size: 18px; font-weight: 600; color: #c8a84b; }
  .header span { font-size: 13px; color: #8a9baa; }
  .container { max-width: 520px; margin: 0 auto; padding: 24px 16px; }
  .card { background: #1a2f45; border-radius: 12px; border: 1px solid #2a4060; padding: 20px; margin-bottom: 16px; }
  label { display: block; font-size: 13px; color: #8a9baa; margin-bottom: 6px; font-weight: 500; }
  input, select, textarea {
    width: 100%; background: #0d1b2a; border: 1px solid #2a4060;
    color: #e8e0d0; border-radius: 8px; padding: 12px 14px; font-size: 15px;
    outline: none; transition: border-color .2s;
  }
  input:focus, select:focus, textarea:focus { border-color: #c8a84b; }
  select option { background: #1a2f45; }
  .btn { width: 100%; background: #c8a84b; color: #0d1b2a; border: none;
         border-radius: 10px; padding: 15px; font-size: 16px; font-weight: 700;
         cursor: pointer; transition: opacity .2s; margin-top: 8px; }
  .btn:hover { opacity: .88; }
  .btn:disabled { opacity: .5; cursor: not-allowed; }
  .btn-secondary { background: #2a4060; color: #e8e0d0; font-weight: 500; }
  .upload-area {
    border: 2px dashed #2a4060; border-radius: 10px; padding: 32px 20px;
    text-align: center; cursor: pointer; transition: border-color .2s; position: relative;
  }
  .upload-area:hover, .upload-area.drag { border-color: #c8a84b; }
  .upload-area input[type=file] { position: absolute; inset: 0; opacity: 0; cursor: pointer; }
  .upload-icon { font-size: 36px; margin-bottom: 8px; }
  .upload-area p { font-size: 14px; color: #8a9baa; }
  .preview-img { width: 100%; border-radius: 8px; margin-top: 12px; display: none; }
  .ai-result { background: #0d2a1a; border: 1px solid #1a6b3a; border-radius: 8px;
               padding: 14px; margin-top: 12px; font-size: 13px; display: none; }
  .ai-result .ai-label { color: #4caf80; font-weight: 600; margin-bottom: 8px; }
  .loading { display: none; text-align: center; padding: 16px; color: #c8a84b; }
  .toast { position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%);
           background: #1a6b3a; color: #e8e0d0; padding: 14px 24px; border-radius: 10px;
           font-size: 14px; display: none; z-index: 999; min-width: 280px; text-align: center; }
  .toast.error { background: #6b1a1a; }
  .field-row { margin-bottom: 16px; }
  .login-card { max-width: 360px; margin: 80px auto; }
  .tab-bar { display: flex; gap: 8px; margin-bottom: 20px; }
  .tab { flex: 1; padding: 10px; text-align: center; border-radius: 8px; cursor: pointer;
         background: #0d1b2a; border: 1px solid #2a4060; font-size: 14px; color: #8a9baa; }
  .tab.active { background: #c8a84b; color: #0d1b2a; font-weight: 600; border-color: #c8a84b; }
</style>
</head>
<body>

{% if not logged_in %}
<div class="container">
  <div class="card login-card">
    <div style="text-align:center;margin-bottom:24px">
      <div style="font-size:32px;margin-bottom:8px">🏖️</div>
      <h2 style="color:#c8a84b;font-size:20px">RENTY Beach</h2>
      <p style="color:#8a9baa;font-size:13px;margin-top:4px">Sistema de Egresos</p>
    </div>
    <div class="field-row">
      <label>Contraseña</label>
      <input type="password" id="pwd" placeholder="Ingresá la contraseña" onkeyup="if(event.key==='Enter')login()">
    </div>
    <button class="btn" onclick="login()">Ingresar</button>
  </div>
</div>
<script>
function login() {
  const pwd = document.getElementById('pwd').value;
  fetch('/login', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({password: pwd})})
  .then(r => r.json()).then(d => {
    if(d.ok) location.reload(); else showToast('Contraseña incorrecta', true);
  });
}
</script>

{% else %}

<div class="header">
  <span style="font-size:24px">🏖️</span>
  <div>
    <h1>RENTY Beach — Egresos</h1>
    <span>Cargá un gasto o comprobante</span>
  </div>
  <a href="/logout" style="margin-left:auto;color:#8a9baa;text-decoration:none;font-size:13px">Salir</a>
</div>

<div class="container">
  <div class="tab-bar">
    <div class="tab active" id="tab-foto" onclick="setTab('foto')">📸 Foto</div>
    <div class="tab" id="tab-manual" onclick="setTab('manual')">✏️ Manual</div>
  </div>

  <!-- TAB FOTO -->
  <div id="pane-foto">
    <div class="card">
      <div class="field-row">
        <label>Comprobante o factura</label>
        <div class="upload-area" id="uploadArea">
          <input type="file" id="fileInput" accept="image/*" capture="environment" onchange="handleFile(this)">
          <div class="upload-icon">📷</div>
          <p>Tocá para sacar foto o subir imagen</p>
        </div>
        <img id="previewImg" class="preview-img">
      </div>
      <div class="loading" id="loading">🤖 Leyendo comprobante con IA...</div>
      <div class="ai-result" id="aiResult">
        <div class="ai-label">✅ Datos extraídos por IA</div>
        <div id="aiText"></div>
      </div>
    </div>

    <div class="card" id="formCard" style="display:none">
      <div class="field-row">
        <label>Monto (Gs)</label>
        <input type="number" id="monto" placeholder="ej: 150000">
      </div>
      <div class="field-row">
        <label>Categoría</label>
        <select id="categoria">
          {% for cat in categorias %}
          <option>{{ cat }}</option>
          {% endfor %}
        </select>
      </div>
      <div class="field-row">
        <label>Descripción</label>
        <input type="text" id="descripcion" placeholder="ej: Compra limpieza, Servicio agua">
      </div>
      <div class="field-row">
        <label>Fecha</label>
        <input type="date" id="fecha" value="{{ hoy }}">
      </div>
      <div class="field-row">
        <label>Responsable</label>
        <select id="responsable">
          {% for r in responsables %}
          <option>{{ r }}</option>
          {% endfor %}
        </select>
      </div>
      <div class="field-row">
        <label>Observaciones (opcional)</label>
        <input type="text" id="observaciones" placeholder="Cualquier dato extra">
      </div>
      <button class="btn" id="btnGuardar" onclick="guardar()">💾 Guardar egreso</button>
    </div>
  </div>

  <!-- TAB MANUAL -->
  <div id="pane-manual" style="display:none">
    <div class="card">
      <div class="field-row">
        <label>Monto (Gs)</label>
        <input type="number" id="m-monto" placeholder="ej: 3500000">
      </div>
      <div class="field-row">
        <label>Categoría</label>
        <select id="m-categoria">
          {% for cat in categorias %}
          <option>{{ cat }}</option>
          {% endfor %}
        </select>
      </div>
      <div class="field-row">
        <label>Descripción</label>
        <input type="text" id="m-descripcion" placeholder="ej: Salario Juan, Pago luz mayo">
      </div>
      <div class="field-row">
        <label>Fecha</label>
        <input type="date" id="m-fecha" value="{{ hoy }}">
      </div>
      <div class="field-row">
        <label>Responsable</label>
        <select id="m-responsable">
          {% for r in responsables %}
          <option>{{ r }}</option>
          {% endfor %}
        </select>
      </div>
      <div class="field-row">
        <label>Observaciones (opcional)</label>
        <input type="text" id="m-observaciones">
      </div>
      <button class="btn" onclick="guardarManual()">💾 Guardar egreso</button>
    </div>
  </div>
</div>

<div class="toast" id="toast"></div>

<script>
let imageB64 = null;

function setTab(t) {
  document.getElementById('tab-foto').classList.toggle('active', t==='foto');
  document.getElementById('tab-manual').classList.toggle('active', t==='manual');
  document.getElementById('pane-foto').style.display = t==='foto' ? '' : 'none';
  document.getElementById('pane-manual').style.display = t==='manual' ? '' : 'none';
}

function showToast(msg, err=false) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className = 'toast' + (err ? ' error' : '');
  t.style.display = 'block';
  setTimeout(() => t.style.display = 'none', 3500);
}

function handleFile(input) {
  const file = input.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = e => {
    const dataUrl = e.target.result;
    document.getElementById('previewImg').src = dataUrl;
    document.getElementById('previewImg').style.display = 'block';
    imageB64 = dataUrl.split(',')[1];
    analizarImagen(imageB64, file.type);
  };
  reader.readAsDataURL(file);
}

function analizarImagen(b64, tipo) {
  document.getElementById('loading').style.display = 'block';
  document.getElementById('aiResult').style.display = 'none';
  document.getElementById('formCard').style.display = 'none';

  fetch('/analizar', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({image: b64, media_type: tipo || 'image/jpeg'})
  })
  .then(r => r.json())
  .then(d => {
    document.getElementById('loading').style.display = 'none';
    if (d.error) { showToast('No pude leer la imagen, completá manualmente', true); }
    else {
      document.getElementById('aiText').innerHTML =
        `💰 Monto: <b>Gs. ${(d.monto||0).toLocaleString('es-PY')}</b><br>` +
        `🏷️ Categoría: ${d.categoria_sugerida}<br>` +
        `📝 Descripción: ${d.descripcion}`;
      document.getElementById('aiResult').style.display = 'block';
      if (d.monto) document.getElementById('monto').value = d.monto;
      if (d.descripcion) document.getElementById('descripcion').value = d.descripcion;
      if (d.fecha) document.getElementById('fecha').value = fechaParaInput(d.fecha);
      if (d.categoria_sugerida) {
        const sel = document.getElementById('categoria');
        for (let o of sel.options) if (o.text === d.categoria_sugerida) { sel.value = o.value; break; }
      }
      if (d.observaciones) document.getElementById('observaciones').value = d.observaciones;
    }
    document.getElementById('formCard').style.display = 'block';
  })
  .catch(() => {
    document.getElementById('loading').style.display = 'none';
    document.getElementById('formCard').style.display = 'block';
    showToast('Error de conexión', true);
  });
}

function fechaParaInput(str) {
  if (!str) return '';
  const p = str.split('/');
  if (p.length === 3) return `${p[2]}-${p[1].padStart(2,'0')}-${p[0].padStart(2,'0')}`;
  return '';
}

function guardar() {
  const monto = document.getElementById('monto').value;
  if (!monto) { showToast('Ingresá el monto', true); return; }
  const btn = document.getElementById('btnGuardar');
  btn.disabled = true; btn.textContent = 'Guardando...';
  fetch('/guardar', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      monto: parseInt(monto),
      categoria: document.getElementById('categoria').value,
      descripcion: document.getElementById('descripcion').value,
      fecha: document.getElementById('fecha').value,
      responsable: document.getElementById('responsable').value,
      observaciones: document.getElementById('observaciones').value,
      metodo: 'Web (Foto)',
    })
  })
  .then(r => r.json()).then(d => {
    btn.disabled = false; btn.textContent = '💾 Guardar egreso';
    if (d.ok) {
      showToast('✅ Egreso guardado correctamente');
      setTimeout(() => location.reload(), 1800);
    } else { showToast(d.error || 'Error al guardar', true); }
  });
}

function guardarManual() {
  const monto = document.getElementById('m-monto').value;
  if (!monto) { showToast('Ingresá el monto', true); return; }
  fetch('/guardar', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      monto: parseInt(monto),
      categoria: document.getElementById('m-categoria').value,
      descripcion: document.getElementById('m-descripcion').value,
      fecha: document.getElementById('m-fecha').value,
      responsable: document.getElementById('m-responsable').value,
      observaciones: document.getElementById('m-observaciones').value,
      metodo: 'Web (Manual)',
    })
  })
  .then(r => r.json()).then(d => {
    if (d.ok) { showToast('✅ Egreso guardado'); setTimeout(() => location.reload(), 1800); }
    else showToast(d.error || 'Error', true);
  });
}
</script>
{% endif %}
</body>
</html>"""


@app.route("/")
def index():
    return render_template_string(HTML,
        logged_in=session.get("logged_in"),
        categorias=CATEGORIAS,
        responsables=RESPONSABLES,
        hoy=datetime.date.today().isoformat()
    )


@app.route("/login", methods=["POST"])
def login():
    data = request.get_json()
    if data.get("password") == APP_PASSWORD:
        session["logged_in"] = True
        return jsonify({"ok": True})
    return jsonify({"ok": False})


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


@app.route("/analizar", methods=["POST"])
def analizar():
    if not session.get("logged_in"):
        return jsonify({"error": "No autorizado"}), 403
    data = request.get_json()
    try:
        resultado = analizar_imagen(data["image"], data.get("media_type", "image/jpeg"))
        return jsonify(resultado)
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/guardar", methods=["POST"])
def guardar():
    if not session.get("logged_in"):
        return jsonify({"error": "No autorizado"}), 403
    data = request.get_json()
    try:
        # Convertir fecha de YYYY-MM-DD a DD/MM/YYYY
        fecha_raw = data.get("fecha", "")
        try:
            fd = datetime.date.fromisoformat(fecha_raw)
            fecha = fd.strftime("%d/%m/%Y")
        except Exception:
            fecha = datetime.date.today().strftime("%d/%m/%Y")

        ws = get_sheet()
        ws.append_row([
            fecha,
            datetime.datetime.now().strftime("%H:%M"),
            data.get("monto", 0),
            data.get("categoria", "Otros"),
            data.get("descripcion", ""),
            data.get("responsable", ""),
            data.get("metodo", "Web"),
            data.get("observaciones", ""),
        ])
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"error": str(e)})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
