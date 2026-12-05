import json
import random
import threading
import unicodedata
from socket import *
import generador
import homogeneizar
import main as pipeline
import rutas_maps

HOST = ""            # "" = escuchar en todas las interfaces (acepta clientes de otros equipos)
PORT = 12000
TAM_MAXIMO = 1_000_000  # tamaño máximo de una petición, en bytes (protección)

# Datos compartidos entre todos los hilos. Cada cliente se atiende en un hilo distinto,
# así que el acceso a los datos se protege con un cerrojo (lock).
datos_memoria = []
cerrojo_datos = threading.Lock()
cerrojo_actualizacion = threading.Lock()   # evita dos actualizaciones a la vez


def normalizar_texto(t):
    n = unicodedata.normalize("NFD", (t or "").lower())
    return "".join(c for c in n if unicodedata.category(c) != "Mn")


def cargar_datos_seguro():
    try:
        datos = generador.cargar_datos()
        print(f"[OK] Datos cargados en memoria ({len(datos)} registros).")
        return datos
    except FileNotFoundError:
        print("[AVISO] No existe homogeneizado.json. Descargando datos...")
        pipeline.descargar_todo()
        homogeneizar.main()
        datos = generador.cargar_datos()
        print(f"[OK] Datos cargados en memoria ({len(datos)} registros).")
        return datos


def generar_excusa_por_modo(datos_memoria, modo, info_ruta):
    """Cruza las vías/líneas de un modo (coche, metro, caminando) con datos reales."""
    vias = info_ruta.get("vias", [])
    vias_norm = [normalizar_texto(v) for v in vias if len(v) >= 2]

    # Qué tipos de incidencia del proyecto encajan con cada medio de transporte
    tipos_por_modo = {
        "coche": {"trafico", "obras", "corte_calle"},
        "metro": {"meteo", "corte_calle", "obras"},
        "caminando": {"obras", "corte_calle", "meteo", "bici"},
    }
    tipos_permitidos = tipos_por_modo.get(modo, {"trafico", "obras", "corte_calle", "meteo", "bici"})

    coincidencias = []
    for reg in datos_memoria:
        if reg.get("tipo") not in tipos_permitidos:
            continue
        desc_norm = normalizar_texto(reg.get("descripcion"))
        zona_norm = normalizar_texto(reg.get("zona"))

        for via in vias_norm:
            nucleo = via.replace("calle ", "").replace("avenida ", "").replace("av. ", "").strip()
            if len(nucleo) >= 3 and (nucleo in desc_norm or nucleo in zona_norm):
                coincidencias.append(reg)
                break

    if coincidencias:
        elegido = random.choice(coincidencias)
        desc = elegido["descripcion"]
        if elegido["fuente"] in ("dgt", "eventos"):
            desc = "había " + desc
        return {
            "excusa": f"{random.choice(generador.INICIOS)}{desc} justo en mi trayecto.",
            "coincidencia_exacta": True,
            "fuente": generador.NOMBRE_FUENTE.get(elegido["fuente"], elegido["fuente"]),
            "zona": elegido.get("zona") or "Valencia",
        }

    # Si no hay incidencia exacta en esas calles, elegimos una coherente con ese transporte
    candidatos = [r for r in datos_memoria if r.get("tipo") in tipos_permitidos] or datos_memoria
    elegido = random.choice(candidatos)
    desc = elegido["descripcion"]
    if elegido["fuente"] in ("dgt", "eventos"):
        desc = "había " + desc

    # Sin coincidencia en el trayecto: la excusa es real, pero NO se dice que esté en la ruta
    return {
        "excusa": f"{random.choice(generador.INICIOS)}{desc}.",
        "coincidencia_exacta": False,
        "fuente": generador.NOMBRE_FUENTE.get(elegido["fuente"], elegido["fuente"]),
        "zona": elegido.get("zona") or "Valencia",
    }


def ip_local():
    """IP de este equipo en la red local, para decirles a los clientes a dónde conectarse."""
    s = socket(AF_INET, SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))  # no envía nada: solo sirve para que el sistema elija la interfaz
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def recibir_mensaje(conexion):
    """Lee la petición completa.

    TCP entrega un flujo de bytes: un mensaje puede llegar en varios trozos. El cliente,
    al terminar de enviar, cierra su lado de escritura (shutdown), así que leemos
    hasta que recv devuelve b"" (fin del mensaje).
    """
    partes = []
    total = 0
    while True:
        parte = conexion.recv(4096)
        if not parte:
            break
        partes.append(parte)
        total += len(parte)
        if total > TAM_MAXIMO:
            raise ValueError("Petición demasiado grande")
    return b"".join(partes)


def procesar_peticion(peticion, ip_cliente):
    """Decide qué hacer según el campo 'accion' y devuelve la respuesta (un diccionario)."""
    global datos_memoria
    accion = peticion.get("accion", "pedir_excusa")

    with cerrojo_datos:
        datos = datos_memoria   # copia de la referencia: si otro hilo actualiza, no nos afecta a medias

    if accion == "pedir_excusa":
        tipo = peticion.get("tipo")
        excusa, registro = generador.generar_excusa(datos, tipo=tipo)
        print(f"[PETICIÓN] {ip_cliente} pidió tipo='{tipo}' -> Enviada excusa.")
        if excusa is None:
            return {"estado": "sin_datos", "mensaje": f"No hay datos disponibles para el tipo '{tipo}'."}
        return {
            "estado": "ok",
            "excusa": excusa,
            "fuente": generador.NOMBRE_FUENTE.get(registro["fuente"], registro["fuente"]),
            "zona": registro.get("zona") or "Valencia",
            "tipo": registro.get("tipo"),
        }

    if accion == "excusa_ruta":
        origen = peticion.get("origen", "").strip()
        destino = peticion.get("destino", "").strip()
        if not origen or not destino:
            return {"estado": "error", "mensaje": "Faltan el origen o el destino."}
        print(f"[RUTA MULTIMODAL] {ip_cliente} consulta ({origen}) -> ({destino})...")

        rutas = rutas_maps.obtener_rutas_multimodal(origen, destino, headless=True)
        detalles_modos = {}
        for modo in ("coche", "metro", "caminando"):
            info = rutas.get(modo, {"duracion": "No disponible", "vias": [], "pasos": []})
            excusa_info = generar_excusa_por_modo(datos, modo, info)
            detalles_modos[modo] = {
                "duracion": info["duracion"],
                "vias": info["vias"],
                "excusa": excusa_info["excusa"],
                "coincidencia_exacta": excusa_info["coincidencia_exacta"],
                "fuente": excusa_info["fuente"],
                "zona": excusa_info["zona"],
            }
        print(f"[RUTA MULTIMODAL] Enviados itinerarios de coche, metro y caminando a {ip_cliente}.")
        return {"estado": "ok", "modos": detalles_modos}

    if accion == "actualizar_datos":
        # Si ya hay una actualización en marcha, no se lanza otra
        if not cerrojo_actualizacion.acquire(blocking=False):
            return {"estado": "error", "mensaje": "Ya hay una actualización en marcha. Prueba en un momento."}
        try:
            print(f"[ACTUALIZACIÓN] {ip_cliente} solicitó recargar datos de APIs...")
            pipeline.descargar_todo()
            homogeneizar.main()
            nuevos = generador.cargar_datos()
            with cerrojo_datos:
                datos_memoria = nuevos
            print("[ACTUALIZACIÓN] Completada con éxito.")
            return {"estado": "ok", "mensaje": f"Datos actualizados en el servidor ({len(nuevos)} registros)."}
        finally:
            cerrojo_actualizacion.release()

    if accion == "estado":
        # Petición ligera para comprobar que el servidor responde (la usa la app de Streamlit)
        por_tipo = {}
        for r in datos:
            por_tipo[r["tipo"]] = por_tipo.get(r["tipo"], 0) + 1
        return {"estado": "ok", "registros": len(datos), "tipos": sorted(por_tipo), "por_tipo": por_tipo}

    return {"estado": "error", "mensaje": "Acción no válida."}


def atender_cliente(connectionSocket, clientAddress):
    """Atiende UNA conexión: recibe la petición, la procesa y envía la respuesta.

    Se ejecuta en su propio hilo, así que mientras un cliente espera una ruta
    (que tarda ~15 s), los demás siguen siendo atendidos.
    """
    try:
        mensaje_bytes = recibir_mensaje(connectionSocket)
        if not mensaje_bytes:
            return
        peticion = json.loads(mensaje_bytes.decode("utf-8"))
        respuesta = procesar_peticion(peticion, clientAddress[0])
    except Exception as e:
        respuesta = {"estado": "error", "mensaje": f"Error interno: {str(e)}"}

    try:
        connectionSocket.sendall(json.dumps(respuesta, ensure_ascii=False).encode("utf-8"))
    except OSError:
        pass  # el cliente se ha desconectado antes de recibir la respuesta
    finally:
        connectionSocket.close()   # cerrar indica al cliente que la respuesta ha terminado


def iniciar_servidor():
    global datos_memoria
    datos_memoria = cargar_datos_seguro()

    serverSocket = socket(AF_INET, SOCK_STREAM)          # TCP sobre IPv4
    serverSocket.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)  # reutilizar el puerto al reiniciar
    serverSocket.bind((HOST, PORT))
    serverSocket.listen(5)

    print(f"\n>>> SERVIDOR LISTO en el puerto {PORT} <<<")
    print(f"Los clientes de otros equipos deben conectarse a: {ip_local()}:{PORT}")
    print("Esperando peticiones de usuarios (Ctrl+C para apagar)...\n")

    try:
        while True:
            connectionSocket, clientAddress = serverSocket.accept()
            # Un hilo por cliente: el bucle vuelve enseguida a aceptar nuevas conexiones
            hilo = threading.Thread(target=atender_cliente, args=(connectionSocket, clientAddress), daemon=True)
            hilo.start()
    except KeyboardInterrupt:
        print("\nServidor apagado.")
    finally:
        serverSocket.close()


if __name__ == "__main__":
    iniciar_servidor()