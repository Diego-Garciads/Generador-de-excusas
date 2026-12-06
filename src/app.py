"""Interfaz web del generador de excusas (Streamlit).

Es un CLIENTE más del servidor: no genera las excusas por su cuenta, sino que se las
pide a servidor.py por sockets TCP, igual que cliente.py (reutiliza su función
enviar_peticion). Así la interfaz usa la misma comunicación que el resto del proyecto.

Uso (con servidor.py ya encendido):
    streamlit run src/app.py
"""
import html
import json
import re
import sys
from datetime import datetime

import streamlit as st

import cliente  # reutilizamos enviar_peticion(): la comunicación por sockets

# Una app de Streamlit no se ejecuta con "python app.py": la tiene que arrancar Streamlit.
if not st.runtime.exists():
    sys.exit("Esta app se abre con:  streamlit run src/app.py   (o: python -m streamlit run src/app.py)")

# Servidor al que se conecta la app (se rellena con lo que se escribe en la barra lateral)
IP = "127.0.0.1"
PUERTO = 12000

# Tipos de excusa: etiqueta que ve el usuario -> tipo que entiende el servidor
TIPOS = {
    "🎲 Sorpréndeme": None,
    "🚗 Tráfico": "trafico",
    "🚧 Obras": "obras",
    "⛔ Calle cortada": "corte_calle",
    "🚲 Valenbisi": "bici",
    "🌧️ Tiempo": "meteo",
    "🚌 Autobús": "bus",
}

# Icono y nombre de cada tipo, para el recuento de la portada
NOMBRE_TIPO = {
    "trafico": ("🚗", "de tráfico"), "obras": ("🚧", "de obras"), "corte_calle": ("⛔", "de calles cortadas"),
    "bici": ("🚲", "de Valenbisi"), "meteo": ("🌧️", "del tiempo"), "bus": ("🚌", "de autobús"),
}

# Nombre corto de cada fuente para que quepa en el sello
NOMBRE_SELLO = {"Ayuntamiento de Valencia": "Ayto. de Valencia", "EMT Valencia": "EMT"}

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]

MODOS = {"coche": ("🚗", "En coche"), "metro": ("🚇", "En transporte público"), "caminando": ("🚶", "A pie")}


# ---------------- Estilo ----------------

ESTILO = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400;12..96,600;12..96,800&display=swap');

:root {
  --azulejo: #1F4E9A;      /* azul de azulejo valenciano */
  --azulejo-claro: #EAF0FA;
  --naranja: #F08A24;      /* naranja valenciano: el acento */
  --tinta: #1C2230;
  --gris: #5B6475;
  --verde: #2E7D4F;
}

.block-container { padding-top: 2.5rem; }
h1, h2, h3, .titular { font-family: 'Bricolage Grotesque', sans-serif !important; color: var(--tinta); }

/* Franja de azulejos valencianos (dibujada con CSS: rombos azules y un punto naranja) */
.azulejos {
  height: 26px; border-radius: 3px; margin-bottom: 1.4rem;
  background:
    radial-gradient(circle, var(--naranja) 0 2.5px, transparent 3px) 0 0 / 26px 26px,
    conic-gradient(from 45deg, var(--azulejo) 25%, #fff 0 50%, var(--azulejo) 0 75%, #fff 0) 0 0 / 26px 26px;
  border: 2px solid var(--azulejo);
}

/* Cabecera */
.cabecera { padding: 0 0 1.25rem 0; border-bottom: 3px solid var(--azulejo); margin-bottom: 1.5rem; }
.recuento { margin-top: 0.9rem; display: flex; flex-wrap: wrap; gap: 0.4rem; }
.recuento span { background: var(--azulejo-claro); color: var(--azulejo); border-radius: 999px;
                 padding: 0.2rem 0.7rem; font-size: 0.9rem; }
.recuento b { font-family: 'Bricolage Grotesque', sans-serif; }
.cabecera h1 { font-size: 3.2rem; font-weight: 800; line-height: 1.05; margin: 0; letter-spacing: -0.02em; }
.cabecera p { font-size: 1.15rem; color: var(--gris); margin: 0.6rem 0 0 0; max-width: 46rem; }
.cabecera .ahora { color: var(--azulejo); font-weight: 600; }

/* El justificante: la excusa como un papel con el sello de la fuente */
.justificante {
  position: relative; background: #fff; border: 1px solid #D9DEE8; border-left: 8px solid var(--naranja);
  border-radius: 6px; padding: 1.2rem 9.5rem 1.4rem 1.8rem; margin: 1rem 0 0.5rem 0;
  box-shadow: 0 2px 0 #D9DEE8;
  /* líneas de papel pautado muy suaves */
  background-image: repeating-linear-gradient(#fff 0 2.15rem, #F1F4FA 2.15rem calc(2.15rem + 1px));
}
.justificante .membrete { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 0.5rem;
  color: var(--gris); font-size: 0.85rem; border-bottom: 1px dashed #C9D1E0; padding-bottom: 0.6rem; margin-bottom: 0.9rem; }
.justificante .membrete b { color: var(--azulejo); font-size: 0.95rem; }
.justificante .texto { font-family: 'Bricolage Grotesque', sans-serif; font-size: 1.6rem; line-height: 1.3; color: var(--tinta); }
.justificante .pie { margin-top: 0.9rem; color: var(--gris); font-size: 0.95rem; }
.sello {
  position: absolute; right: 1.4rem; top: 50%; transform: translateY(-50%) rotate(-12deg);
  width: 7rem; height: 7rem; border-radius: 50%; border: 4px double var(--azulejo);
  display: flex; align-items: center; justify-content: center; text-align: center;
  color: var(--azulejo); font-weight: 800; font-size: 0.95rem; line-height: 1.15; padding: 0.5rem;
  text-transform: uppercase; background: rgba(234, 240, 250, 0.6);
  animation: sellar 0.45s cubic-bezier(.2, 1.4, .4, 1) both;   /* el sello "cae" sobre el papel */
}
@keyframes sellar {
  from { opacity: 0; transform: translateY(-50%) rotate(-30deg) scale(1.8); }
  to   { opacity: 1; transform: translateY(-50%) rotate(-12deg) scale(1); }
}
@media (prefers-reduced-motion: reduce) { .sello { animation: none; } }

/* Hueco antes de pedir la primera excusa */
.vacio { border: 2px dashed #C9D1E0; border-radius: 6px; padding: 1.6rem; margin: 1rem 0; color: var(--gris);
         text-align: center; font-size: 1.05rem; }
.sello.largo { font-size: 0.78rem; }
.sello small { display: block; font-weight: 600; font-size: 0.66rem; margin-bottom: 3px; letter-spacing: 0.04em; }

/* Rutas: una tarjeta por medio de transporte */
.modo { background: #fff; border: 1px solid #D9DEE8; border-radius: 6px; padding: 1.1rem 1.2rem; height: 100%; }
.modo.rapida { border: 2px solid var(--azulejo); }
.etiqueta-rapida { float: right; background: var(--azulejo); color: #fff; border-radius: 4px;
                   font-size: 0.75rem; font-weight: 600; padding: 0.1rem 0.45rem; }
.modo .nombre { font-weight: 600; color: var(--gris); }
.modo .minutos { font-family: 'Bricolage Grotesque', sans-serif; font-size: 2.2rem; font-weight: 800;
                 color: var(--azulejo); line-height: 1.1; white-space: nowrap; }
.modo .vias { margin: 0.6rem 0; }
.via { display: inline-block; background: var(--azulejo-claro); color: var(--azulejo); border-radius: 4px;
       padding: 0.1rem 0.45rem; margin: 0 0.25rem 0.3rem 0; font-size: 0.82rem; }
.modo .excusa { border-left: 4px solid var(--naranja); padding-left: 0.7rem; color: var(--tinta); font-size: 1.02rem; }
.modo .fuente { color: var(--gris); font-size: 0.85rem; margin-top: 0.5rem; }
.en-ruta { display: inline-block; background: #E5F3EA; color: var(--verde); font-weight: 600; font-size: 0.85rem;
           border-radius: 4px; padding: 0.15rem 0.5rem; margin-bottom: 0.5rem; }

/* Botón principal en naranja */
.stButton > button[kind="primary"] { background: var(--naranja); border-color: var(--naranja); font-weight: 600; }
.stButton > button[kind="primary"]:hover { background: #D9741A; border-color: #D9741A; }

@media (max-width: 700px) {
  .cabecera h1 { font-size: 2.3rem; }
  .justificante { padding-right: 1.4rem; }
  .sello { position: static; transform: rotate(-8deg); margin-top: 1rem; animation: none; }
}
</style>
"""


# ---------------- Comunicación con el servidor ----------------

def pedir(payload, pestana, timeout=15):
    """Envía la petición al servidor y la guarda (con la respuesta) para enseñarla después.

    Devuelve la respuesta, o None si no se ha podido hablar con el servidor.
    """
    ip, puerto = IP, PUERTO
    try:
        respuesta = cliente.enviar_peticion(payload, timeout=timeout, ip=ip, puerto=puerto)
    except ConnectionRefusedError:
        st.error(f"No hay ningún servidor escuchando en {ip}:{puerto}. Arranca servidor.py o revisa la IP.")
        return None
    except TimeoutError:
        st.error("El servidor ha tardado demasiado en responder. Vuelve a intentarlo.")
        return None
    except OSError as e:
        st.error(f"No se ha podido conectar con {ip}:{puerto} ({e}).")
        return None

    st.session_state[f"intercambio_{pestana}"] = {"petición enviada": payload, "respuesta recibida": respuesta}
    return respuesta


def estado_servidor():
    """Pregunta al servidor cuántas incidencias tiene. None si no responde."""
    try:
        r = cliente.enviar_peticion({"accion": "estado"}, timeout=3, ip=IP, puerto=PUERTO)
        return r if r.get("estado") == "ok" and "registros" in r else None
    except OSError:
        return None


def minutos(duracion):
    """'1 h 5 min' -> 65; '16 min' -> 16. None si no se entiende."""
    h = re.search(r"(\d+)\s*h", duracion or "")
    m = re.search(r"(\d+)\s*min", duracion or "")
    if not h and not m:
        return None
    return (int(h.group(1)) * 60 if h else 0) + (int(m.group(1)) if m else 0)


def mostrar_intercambio(pestana):
    """Muestra el JSON que ha viajado por el socket en esta pestaña (para explicar el protocolo)."""
    intercambio = st.session_state.get(f"intercambio_{pestana}")
    if intercambio:
        with st.expander("Ver el mensaje que ha viajado por el socket"):
            st.code(json.dumps(intercambio, indent=2, ensure_ascii=False), language="json")


def fecha_es(momento):
    """5 de diciembre de 2026, 17:50"""
    return f"{momento.day} de {MESES[momento.month - 1]} de {momento.year}, {momento:%H:%M}"


def justificante(excusa, fuente, zona):
    """Dibuja la excusa como un justificante con el sello de la fuente oficial."""
    st.session_state.numero = st.session_state.get("numero", 0) + 1
    sello = NOMBRE_SELLO.get(fuente, fuente)
    st.markdown(f"""
    <div class="justificante">
      <div class="membrete"><b>Justificante de retraso</b>
        <span>Nº {st.session_state.numero:04d} · Valencia, {fecha_es(datetime.now())}</span></div>
      <div class="texto">«{html.escape(excusa)}»</div>
      <div class="pie">Lo puedes comprobar: {html.escape(fuente)}, en {html.escape(zona)}.</div>
      <div class="sello{' largo' if len(sello) > 9 else ''}"><div><small>dato real</small>{html.escape(sello)}</div></div>
    </div>""", unsafe_allow_html=True)


# ---------------- Página ----------------

st.set_page_config(page_title="Generador de excusas", page_icon="⏰", layout="wide")
st.markdown(ESTILO, unsafe_allow_html=True)

# Barra lateral: a qué servidor nos conectamos
with st.sidebar:
    st.subheader("Conexión")
    IP = st.text_input("IP del servidor", value="127.0.0.1",
                       help="127.0.0.1 si servidor.py está en este ordenador; si no, la IP que muestra al arrancar.").strip()
    PUERTO = int(st.number_input("Puerto", value=12000, step=1))
    estado = estado_servidor()
    if estado:
        st.success(f"Conectado a {IP}:{PUERTO}")
    else:
        st.error("Sin conexión con el servidor")
    st.caption("Esta página es un cliente: pide las excusas a servidor.py por sockets TCP.")

# Cabecera
if estado:
    ahora = f'<span class="ahora">Ahora mismo hay {estado["registros"]} incidencias reales en Valencia para elegir.</span>'
else:
    ahora = "Arranca servidor.py para empezar."
recuento = ""
if estado and estado.get("por_tipo"):
    partes = [f"<span>{NOMBRE_TIPO.get(t, ('•', t))[0]} <b>{n}</b> {NOMBRE_TIPO.get(t, ('', t))[1]}</span>"
              for t, n in sorted(estado["por_tipo"].items(), key=lambda x: -x[1])]
    recuento = f'<div class="recuento">{"".join(partes)}</div>'
st.markdown(f"""
<div class="azulejos"></div>
<div class="cabecera">
  <h1>¿Llegas tarde?</h1>
  <p>Te damos una excusa que nadie puede desmentir: sale de lo que está pasando de verdad en
  las calles de Valencia. {ahora}</p>
  {recuento}
</div>""", unsafe_allow_html=True)

pestana_tipo, pestana_ruta, pestana_actualizar = st.tabs(["Una excusa", "Una excusa para mi trayecto", "Actualizar datos"])

# --- 1. Excusa de un tipo ---
with pestana_tipo:
    eleccion = st.segmented_control("¿Qué te ha pasado?", list(TIPOS), default="🎲 Sorpréndeme")
    if st.button("Dame una excusa", type="primary"):
        r = pedir({"accion": "pedir_excusa", "tipo": TIPOS.get(eleccion)}, "tipo")
        if r and r.get("estado") == "ok":
            justificante(r["excusa"], r["fuente"], r["zona"])
        elif r:
            st.info(f"{r.get('mensaje', 'Sin respuesta')} Prueba con otro tipo.")
    else:
        st.markdown('<div class="vacio">Elige qué te ha pasado y pulsa <b>Dame una excusa</b>: '
                    'aquí aparecerá tu justificante.</div>', unsafe_allow_html=True)
    mostrar_intercambio("tipo")

# --- 2. Excusa según la ruta (Google Maps con Selenium, en el servidor) ---
with pestana_ruta:
    st.write("Escribe de dónde vienes y adónde vas. El servidor calcula tu trayecto en Google Maps "
             "y busca incidencias reales en las calles por las que pasas.")
    col1, col2 = st.columns(2)
    origen = col1.text_input("Vengo de", placeholder="Plaza del Ayuntamiento, Valencia")
    destino = col2.text_input("Voy a", placeholder="Universitat Politècnica de València")

    if st.button("Buscar excusa para mi trayecto", type="primary"):
        if not origen or not destino:
            st.info("Escribe de dónde vienes y adónde vas.")
        else:
            with st.spinner("Calculando el trayecto en coche, transporte público y a pie (unos 15 segundos)…"):
                r = pedir({"accion": "excusa_ruta", "origen": origen, "destino": destino}, "ruta", timeout=90)
            if r and r.get("estado") == "ok":
                # ¿Qué medio de transporte es el más rápido?
                tiempos = {m: minutos(r["modos"].get(m, {}).get("duracion")) for m in MODOS}
                tiempos = {m: t for m, t in tiempos.items() if t is not None}
                mas_rapido = min(tiempos, key=tiempos.get) if tiempos else None

                for col, (modo, (icono, nombre)) in zip(st.columns(3), MODOS.items()):
                    d = r["modos"].get(modo, {})
                    rapida = modo == mas_rapido
                    vias = "".join(f'<span class="via">{html.escape(v)}</span>' for v in d.get("vias", [])[:8])
                    en_ruta = '<div class="en-ruta">En tu trayecto</div>' if d.get("coincidencia_exacta") else ""
                    col.markdown(f"""
                    <div class="modo{' rapida' if rapida else ''}">
                      {'<span class="etiqueta-rapida">La más rápida</span>' if rapida else ''}
                      <div class="nombre">{icono} {nombre}</div>
                      <div class="minutos">{html.escape(d.get("duracion", "?"))}</div>
                      <div class="vias">{vias or '<span class="via">sin datos de vías</span>'}</div>
                      {en_ruta}
                      <div class="excusa">{html.escape(d.get("excusa", ""))}</div>
                      <div class="fuente">Fuente: {html.escape(str(d.get("fuente")))}, en {html.escape(str(d.get("zona")))}</div>
                    </div>""", unsafe_allow_html=True)
            elif r:
                st.info(r.get("mensaje", "Sin respuesta"))
    mostrar_intercambio("ruta")

# --- 3. Actualizar los datos del servidor ---
with pestana_actualizar:
    st.write("El servidor vuelve a descargar todas las fuentes (DGT, Ayuntamiento, Valenbisi, AEMET) "
             "y las homogeneiza. Todos los clientes conectados verán los datos nuevos.")
    if st.button("Actualizar datos", type="primary"):
        with st.spinner("Descargando y homogeneizando (puede tardar un minuto)…"):
            r = pedir({"accion": "actualizar_datos"}, "actualizar", timeout=300)
        if r and r.get("estado") == "ok":
            st.success(r["mensaje"])
        elif r:
            st.info(r.get("mensaje", "Sin respuesta"))
    mostrar_intercambio("actualizar")
