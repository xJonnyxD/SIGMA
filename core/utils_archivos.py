# core/utils_archivos.py
import os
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
