from flask import Flask, request, render_template_string, send_file,render_template, jsonify
import os
import threading
import time
import uuid
from urllib.parse import quote
from dotenv import load_dotenv
from gestion_download import download_mp3,borrar_archivos
from cola_descargas import cola_descargas
from urls import es_url_youtube

from rutas import BASE_DIR, DOWNLOADS_DIR

load_dotenv(BASE_DIR / '.env')

app = Flask(__name__)

estados_descarga = {}
DIRECTORIO_DESCARGAS = os.path.realpath(DOWNLOADS_DIR)
FORMATOS_PERMITIDOS = ('mp3', 'mp4')
TTL_ESTADO_ACTIVO = 6 * 60 * 60
TTL_ESTADO_TERMINADO = 2 * 60 * 60


def _purgar_estados(ahora=None):
    """Elimina estados caducados para acotar estados_descarga."""
    if ahora is None:
        ahora = time.time()
    for session_id, data in list(estados_descarga.items()):
        estado = data.get('estado')
        ttl = (
            TTL_ESTADO_TERMINADO
            if estado in ('completado', 'error')
            else TTL_ESTADO_ACTIVO
        )
        creado = data.get('creado', ahora)
        if ahora - creado > ttl:
            estados_descarga.pop(session_id, None)


def ruta_descarga_segura(archivo):
    """Ruta real del archivo si está dentro de downloads y es un fichero.

    Devuelve None para cualquier ruta externa, directorio o inexistente,
    para no servir nunca archivos ajenos a las descargas (p. ej. el .env).
    """
    if not archivo:
        return None
    if not os.path.isabs(archivo):
        archivo = os.path.join(str(BASE_DIR), archivo)
    ruta = os.path.realpath(archivo)
    if os.path.commonpath([ruta, DIRECTORIO_DESCARGAS]) != DIRECTORIO_DESCARGAS:
        return None
    if not os.path.isfile(ruta):
        return None
    return ruta


def estado_callback_web(estado, session_id, **kwargs):
    if session_id in estados_descarga:
        posicion = kwargs.get('posicion', 0)
        
        if estado == "en_cola":
            estados_descarga[session_id]['estado'] = 'en_cola'
            estados_descarga[session_id]['posicion'] = posicion
            estados_descarga[session_id].setdefault('creado', time.time())
        elif estado == "avance_cola":
            estados_descarga[session_id]['estado'] = 'avance_cola'
            estados_descarga[session_id]['posicion'] = posicion
            estados_descarga[session_id].setdefault('creado', time.time())
        elif estado == "descargando":
            estados_descarga[session_id]['estado'] = 'descargando'
            estados_descarga[session_id]['posicion'] = 0
            estados_descarga[session_id].setdefault('creado', time.time())
        elif estado == "completado":
            archivo = kwargs.get('archivo', '')
            if archivo and not archivo.startswith("Error:"):
                estados_descarga[session_id] = {
                    'estado': 'completado', 
                    'posicion': 0, 
                    'archivo': archivo,
                    'creado': time.time()
                }
            else:
                estados_descarga[session_id] = {
                    'estado': 'error', 
                    'posicion': 0, 
                    'archivo': archivo or 'Error desconocido',
                    'creado': time.time()
                }

@app.route('/', methods=['GET', 'POST'])
def formulario():
    mensaje = ""
    posicion_cola = None
    session_id = None

    if request.method == 'POST':
        _purgar_estados()
        url = request.form.get('url')
        formato = request.form.get('formato')

        if url and formato not in FORMATOS_PERMITIDOS:
            mensaje = "Formato no válido: elige MP3 o MP4."
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return jsonify({'error': mensaje}), 400
            return mensaje, 400
        elif url and not es_url_youtube(url):
            mensaje = "Solo se aceptan URLs de YouTube."
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return jsonify({'error': mensaje}), 400
            return mensaje, 400
        elif url:
            session_id = f"web_{uuid.uuid4().hex}"
            estados_descarga[session_id] = {
                'estado': 'en_cola',
                'posicion': 0,
                'archivo': None,
                'creado': time.time()
            }
            
            def callback_estado(estado, **kwargs):
                estado_callback_web(estado, session_id, **kwargs)
            
            exito, posicion = cola_descargas.agregar(session_id, url, formato, estado_callback=callback_estado)
            
            if not exito:
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return jsonify({'error': posicion})
                mensaje = posicion
            else:
                posicion_cola = posicion
                estados_descarga[session_id]['posicion'] = posicion
                
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return jsonify({'session_id': session_id, 'posicion': posicion})
                
                if posicion == 0:
                    mensaje = "Tu descarga está siendo procesada..."
                else:
                    mensaje = f"Tu descarga está en cola. Posición: {posicion}"

    return render_template('index.html', mensaje=mensaje, posicion_cola=posicion_cola, session_id=session_id)

@app.route('/estado_descarga')
def estado_descarga():
    _purgar_estados()
    session_id = request.args.get('session_id')
    if session_id and session_id in estados_descarga:
        data = estados_descarga[session_id].copy()
        
        posicion_real = cola_descargas.obtener_posicion(session_id)
        
        if posicion_real == 0 and data['estado'] not in ('completado', 'error'):
            data['estado'] = 'descargando'
            data['posicion'] = 1
        elif posicion_real > 0:
            data['estado'] = 'en_cola'
            data['posicion'] = posicion_real
        elif data['estado'] not in ('completado', 'error'):
            data['estado'] = 'desconocido'
        
        if data['estado'] == 'completado' and data['archivo']:
            data['archivo'] = f"/descargar?archivo={quote(data['archivo'], safe='')}"
        return jsonify(data)
    return jsonify({'estado': 'desconocido'})

@app.route('/descargar')
def descargar():
    ruta = ruta_descarga_segura(request.args.get('archivo'))
    if ruta is None:
        return "Archivo no encontrado", 404
    return send_file(ruta, as_attachment=True)
