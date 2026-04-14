# core/utils_archivos.py
import hashlib
import hmac
import os
import time
from pathlib import Path

def obtener_icono_archivo(nombre_archivo):
    """Devuelve el icono según la extensión del archivo"""
    if not nombre_archivo:
        return "📄"
    
    ext = os.path.splitext(nombre_archivo)[1].lower()
    
    iconos = {
        # Documentos
        '.pdf': '📕',
        '.doc': '📘',
        '.docx': '📘',
        '.txt': '📃',
        '.rtf': '📃',
        '.odt': '📘',
        
        # Hojas de cálculo
        '.xls': '📗',
        '.xlsx': '📗',
        '.csv': '📊',
        '.ods': '📗',
        
        # Presentaciones
        '.ppt': '📙',
        '.pptx': '📙',
        '.odp': '📙',
        
        # Imágenes
        '.jpg': '🖼️',
        '.jpeg': '🖼️',
        '.png': '🖼️',
        '.gif': '🖼️',
        '.svg': '🖼️',
        '.bmp': '🖼️',
        '.webp': '🖼️',
        
        # Comprimidos
        '.zip': '📦',
        '.rar': '📦',
        '.7z': '📦',
        '.tar': '📦',
        '.gz': '📦',
        
        # Audio/Video
        '.mp3': '🎵',
        '.mp4': '🎬',
        '.avi': '🎬',
        '.mov': '🎬',
        
        # Código
        '.py': '🐍',
        '.html': '🌐',
        '.css': '🎨',
        '.js': '⚡',
        '.json': '📋',
        '.xml': '📋',
    }
    
    return iconos.get(ext, '📄')


def obtener_color_archivo(nombre_archivo):
    """Devuelve un color según el tipo de archivo"""
    if not nombre_archivo:
        return "#6c757d"
    
    ext = os.path.splitext(nombre_archivo)[1].lower()
    
    colores = {
        # Documentos - Azul
        '.pdf': '#dc3545',  # Rojo para PDF
        '.doc': '#0d6efd',
        '.docx': '#0d6efd',
        '.txt': '#6c757d',
        
        # Excel - Verde
        '.xls': '#198754',
        '.xlsx': '#198754',
        '.csv': '#198754',
        
        # Presentaciones - Naranja
        '.ppt': '#fd7e14',
        '.pptx': '#fd7e14',
        
        # Imágenes - Morado
        '.jpg': '#6f42c1',
        '.jpeg': '#6f42c1',
        '.png': '#6f42c1',
        '.gif': '#6f42c1',
        
        # Comprimidos - Amarillo
        '.zip': '#ffc107',
        '.rar': '#ffc107',
    }
    
    return colores.get(ext, '#6c757d')


def formatear_tamano(tamano_bytes):
    """Convierte bytes a formato legible (KB, MB, GB)"""
    if not tamano_bytes:
        return "0 B"

    for unidad in ['B', 'KB', 'MB', 'GB']:
        if tamano_bytes < 1024.0:
            return f"{tamano_bytes:.1f} {unidad}"
        tamano_bytes /= 1024.0

    return f"{tamano_bytes:.1f} TB"


# ============================================================
# FIRMA DIGITAL DE ARCHIVOS (SIGMA v2)
# ============================================================

def calcular_hash_archivo(archivo) -> str:
    """
    Calcula el hash SHA-256 de un archivo Django (InMemoryUploadedFile o FieldFile).
    Devuelve cadena hexadecimal de 64 caracteres.
    """
    h = hashlib.sha256()
    if hasattr(archivo, 'chunks'):
        for chunk in archivo.chunks():
            h.update(chunk)
    elif hasattr(archivo, 'read'):
        archivo.seek(0)
        while True:
            bloque = archivo.read(65536)
            if not bloque:
                break
            h.update(bloque)
        archivo.seek(0)
    return h.hexdigest()


def generar_token_verificacion(entrega_id: int, archivo_hash: str) -> str:
    """
    Genera un token HMAC-SHA256 para el QR de verificación de documentos.

    El token codifica: entrega_id + hash_archivo + timestamp_creacion.
    Cualquier persona con acceso al QR puede verificar autenticidad en
    /verificar-documento/<token>/ sin necesidad de autenticación.

    Returns:
        Token hexadecimal de 64 caracteres (HMAC-SHA256)
    """
    from django.conf import settings
    timestamp = int(time.time())
    mensaje = f'{entrega_id}:{archivo_hash}:{timestamp}'.encode('utf-8')
    clave = settings.SECRET_KEY.encode('utf-8')
    token_raw = hmac.new(clave, mensaje, hashlib.sha256).hexdigest()
    # Incluir timestamp en el token para decodificarlo después
    return f'{timestamp:x}_{token_raw}'


def verificar_token_documento(token: str, entrega_id: int, archivo_hash: str) -> bool:
    """
    Verifica que el token QR corresponde a la entrega y hash indicados.
    No tiene expiración — el documento es válido mientras no cambie su hash.
    """
    try:
        from django.conf import settings
        partes = token.split('_', 1)
        if len(partes) != 2:
            return False
        timestamp = int(partes[0], 16)
        token_hmac = partes[1]
        mensaje = f'{entrega_id}:{archivo_hash}:{timestamp}'.encode('utf-8')
        clave = settings.SECRET_KEY.encode('utf-8')
        token_esperado = hmac.new(clave, mensaje, hashlib.sha256).hexdigest()
        return hmac.compare_digest(token_hmac, token_esperado)
    except Exception:
        return False
