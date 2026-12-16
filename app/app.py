from flask import Flask, request, render_template_string, send_file,render_template, jsonify
import os
import threading
import uuid
from urllib.parse import quote, urlparse
from dotenv import load_dotenv
from gestion_download import download_mp3,borrar_archivos
from cola_descargas import cola_descargas

load_dotenv()

app = Flask(__name__)

estados_descarga = {}
DIRECTORIO_DESCARGAS = os.path.realpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), 'downloads')
)
FORMATOS_PERMITIDOS = ('mp3', 'mp4')
HOSTS_YOUTUBE = ('youtube.com', 'youtu.be', 'youtube-nocookie.com')


def es_url_youtube(url):
    """True si la URL es http(s) y pertenece a un dominio de YouTube."""
    try:
        partes = urlparse(url)
    except ValueError:
        return False
    if partes.scheme not in ('http', 'https') or not partes.hostname:
        return False
    host = partes.hostname.lower()
    return any(host == h or host.endswith('.' + h) for h in HOSTS_YOUTUBE)


def ruta_descarga_segura(archivo):
    """Ruta real del archivo si está dentro de downloads y es un fichero.

    Devuelve None para cualquier ruta externa, directorio o inexistente,
    para no servir nunca archivos ajenos a las descargas (p. ej. el .env).
    """
    if not archivo:
        return None
    if not os.path.isabs(archivo):
        archivo = os.path.join(os.path.dirname(os.path.abspath(__file__)), archivo)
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
        elif estado == "avance_cola":
            estados_descarga[session_id]['estado'] = 'avance_cola'
            estados_descarga[session_id]['posicion'] = posicion
        elif estado == "descargando":
            estados_descarga[session_id]['estado'] = 'descargando'
            estados_descarga[session_id]['posicion'] = 0
        elif estado == "completado":
            archivo = kwargs.get('archivo', '')
            if archivo and not archivo.startswith("Error:"):
                estados_descarga[session_id] = {
                    'estado': 'completado', 
                    'posicion': 0, 
                    'archivo': archivo
                }
            else:
                estados_descarga[session_id] = {
                    'estado': 'error', 
                    'posicion': 0, 
                    'archivo': archivo or 'Error desconocido'
                }

@app.route('/', methods=['GET', 'POST'])
def formulario():
    mensaje = ""
    posicion_cola = None
    session_id = None

    if request.method == 'POST':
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
            estados_descarga[session_id] = {'estado': 'en_cola', 'posicion': 0, 'archivo': None}
            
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
