# Generador de excusas

Proyecto de Adquisición y Transmisión de Datos (ATD). Genera excusas a partir de datos reales y actuales de Valencia: tráfico (DGT), calles cortadas (Ayuntamiento), Valenbisi, paradas de la EMT y meteorología (AEMET), y rutas de Google Maps.

## Instalación

Requiere Python 3.11 o superior.

```
pip install -r requirements.txt
```

Para descargar los datos de la AEMET hace falta una clave de su API en la variable de entorno `AEMET_API_KEY`. Sin ella, se usan los últimos datos guardados.

La excusa por ruta usa Selenium con Google Chrome, que tiene que estar instalado.

## Uso

La aplicación funciona con un servidor y uno o varios clientes, que se comunican por sockets TCP (puerto 12000). El servidor atiende a cada cliente en un hilo propio, así que varios clientes pueden usarlo a la vez.

```
python src/servidor.py              # carga los datos y espera peticiones; muestra su IP en la red
python src/cliente.py               # cliente de terminal (pregunta la IP del servidor; Enter = este ordenador)
python src/cliente.py 192.168.1.35  # cliente de terminal conectado a un servidor de otro equipo
streamlit run src/app.py            # interfaz web: cliente gráfico que habla con el mismo servidor
```

Desde cualquiera de los clientes se puede pedir una excusa aleatoria o de un tipo, una excusa para una ruta (direcciones o coordenadas de origen y destino; calcula el trayecto en coche, transporte público y a pie con Google Maps) o actualizar los datos del servidor.

Para usarlo desde otro ordenador, los dos equipos tienen que estar en la misma red y el cortafuegos del servidor debe permitir conexiones al puerto 12000.

### Protocolo

Cada conexión transporta una petición y una respuesta, ambas en JSON (UTF-8):

1. El cliente se conecta, envía la petición y cierra su lado de escritura (`shutdown`), lo que indica al servidor que el mensaje ha terminado.
2. El servidor lee hasta el final del mensaje, lo procesa y envía la respuesta.
3. El servidor cierra la conexión, lo que indica al cliente que la respuesta ha terminado.

| `accion` | Campos de la petición | Respuesta |
|---|---|---|
| `pedir_excusa` | `tipo` (opcional) | `estado`, `excusa`, `fuente`, `zona`, `tipo` |
| `excusa_ruta` | `origen`, `destino` | `estado`, `modos` (coche, metro, caminando: duración, vías y excusa) |
| `actualizar_datos` | — | `estado`, `mensaje` |
| `estado` | — | `estado`, `registros`, `tipos` |

Para ejecutar solo el proceso de datos, sin servidor:

```
python src/main.py                    # descarga los datos, los homogeneiza y genera una excusa
python src/main.py --sin-descargar    # usa los datos ya guardados en data/
python src/main.py --tipo trafico     # excusa de un tipo: trafico, obras, corte_calle, bici, meteo, bus
```

## Estructura

| Carpeta / archivo | Contenido |
|---|---|
| `src/dgt.py`, `src/eventos.py`, `src/valenbisi.py`, `src/aemet_*.py` | Descarga de cada fuente; guardan su JSON en `data/` |
| `src/homogeneizar.py` | Une todas las fuentes en un formato común: `data/homogeneizado.json` |
| `src/generador.py` | Genera una excusa a partir de los datos homogeneizados |
| `src/main.py` | Ejecuta el proceso de datos: descarga, homogeneización y excusa |
| `src/servidor.py` | Servidor TCP multihilo: recibe peticiones, genera excusas y actualiza los datos |
| `src/cliente.py` | Cliente de terminal con el menú de opciones |
| `src/app.py` | Cliente web con Streamlit (usa la misma comunicación por sockets) |
| `src/rutas_maps.py` | Obtiene rutas de Google Maps con Selenium para las excusas por trayecto |
| `data/` | Datos descargados y homogeneizados |
| `docs/` | Partes del informe |
| `notebooks/` | Exploración de los datos |

## Fuentes de datos

- DGT: incidencias de tráfico
- Ayuntamiento de Valencia (geoportal): obras y cortes de calle
- Valenbisi: disponibilidad de las estaciones
- EMT Valencia: operatividad de las paradas de autobús
- AEMET OpenData: observaciones meteorológicas. Fuente: © AEMET
- Google Maps: rutas en coche, transporte público y a pie
