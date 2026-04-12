# core/utils_historial.py
from .models import HistorialEntrega

def registrar_historial(entrega, usuario, accion, descripcion, campos_modificados=None):
    """
    Registra un cambio en el historial de una entrega
    
    Args:
        entrega: Objeto Entrega modificado
        usuario: Usuario que realizó el cambio
        accion: Tipo de acción ('creacion', 'edicion', 'archivo', 'visibilidad')
        descripcion: Texto descriptivo del cambio
        campos_modificados: Lista de diccionarios con los campos que cambiaron
    """
    HistorialEntrega.objects.create(
        entrega=entrega,
        usuario=usuario,
        accion=accion,
        descripcion=descripcion,
        campos_modificados=campos_modificados
    )


def comparar_cambios(entrega_antes, entrega_despues, usuario):
    """
    Compara dos instancias de Entrega y registra los cambios
    
    Args:
        entrega_antes: Instancia antes de guardar
        entrega_despues: Instancia después de guardar
        usuario: Usuario que realizó los cambios
    """
    cambios = []
    campos_ignorados = ['fecha_actualizacion', 'ultima_modificacion_por']
    
    for campo in entrega_antes._meta.fields:
        nombre = campo.name
        if nombre in campos_ignorados:
            continue
            
        valor_antes = getattr(entrega_antes, nombre)
        valor_despues = getattr(entrega_despues, nombre)
        
        if valor_antes != valor_despues:
            # Formatear fechas para mejor lectura
            if hasattr(valor_antes, 'strftime'):
                valor_antes = valor_antes.strftime('%d/%m/%Y')
                valor_despues = valor_despues.strftime('%d/%m/%Y')
            
            # Formatear choices (campos con opciones)
            if hasattr(entrega_antes, f'get_{nombre}_display'):
                valor_antes = getattr(entrega_antes, f'get_{nombre}_display')()
                valor_despues = getattr(entrega_despues, f'get_{nombre}_display')()
            
            # Formatear archivos
            if nombre == 'archivo_adjunto':
                valor_antes = 'Sí' if valor_antes else 'No'
                valor_despues = 'Sí' if valor_despues else 'No'
            
            cambios.append({
                'campo': campo.verbose_name or nombre.replace('_', ' ').title(),
                'antes': str(valor_antes),
                'despues': str(valor_despues)
            })
    
    if cambios:
        # Determinar tipo de acción basado en los cambios
        campos_cambiados = [c['campo'].lower() for c in cambios]
        
        if 'archivo adjunto' in ' '.join(campos_cambiados).lower():
            accion = 'archivo'
        elif 'visibilidad' in ' '.join(campos_cambiados).lower():
            accion = 'visibilidad'
        else:
            accion = 'edicion'
        
        descripcion = f"Modificación de {len(cambios)} campo(s): {', '.join([c['campo'] for c in cambios])}"
        
        # Registrar en historial
        registrar_historial(entrega_despues, usuario, accion, descripcion, cambios)
        
        # Actualizar quién modificó
        entrega_despues.ultima_modificacion_por = usuario
        entrega_despues.save(update_fields=['ultima_modificacion_por'])
        
        return True
    return False
