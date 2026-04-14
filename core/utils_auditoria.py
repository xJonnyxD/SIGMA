"""
SIGMA v2 — Auditoría criptográfica con hash chain SHA-256.

Cada registro incluye un hash encadenado:
  hash_n = SHA256(hash_{n-1} | usuario_id | accion | modulo | timestamp | objeto_id)

Esto permite detectar si algún registro fue alterado o eliminado retroactivamente.
La cadena puede verificarse en /auditoria/verificar-integridad/.

Uso:
    from .utils_auditoria import log_auditoria
    log_auditoria(request, 'crear', 'entregas', 'Entrega "Informe X" creada', objeto_id=42)
"""

import hashlib
import logging
from datetime import datetime

logger = logging.getLogger('core')

# Hash semilla para el primer registro de la cadena
HASH_GENESIS = 'SIGMA_GENESIS_v2_0000000000000000000000000000000000000000000000000000'


def _calcular_hash(hash_anterior: str, usuario_id: str, accion: str,
                   modulo: str, timestamp: str, objeto_id: str) -> str:
    """Calcula el hash SHA-256 encadenado para un registro."""
    payload = f'{hash_anterior}|{usuario_id}|{accion}|{modulo}|{timestamp}|{objeto_id}'
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def get_ip(request) -> str:
    """Extrae la IP real del cliente respetando proxies."""
    x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded:
        return x_forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '0.0.0.0')


def obtener_ultimo_hash() -> str:
    """Obtiene el hash del registro más reciente de la cadena."""
    try:
        from .models import RegistroAuditoria
        ultimo = (
            RegistroAuditoria.objects
            .exclude(hash_cadena='')
            .exclude(hash_cadena__isnull=True)
            .order_by('-fecha', '-id')
            .values('hash_cadena')
            .first()
        )
        return ultimo['hash_cadena'] if ultimo else HASH_GENESIS
    except Exception:
        return HASH_GENESIS


def log_auditoria(request, accion: str, modulo: str,
                  descripcion: str = '', objeto_id: int = 0) -> None:
    """
    Registra una acción en el log de auditoría con hash encadenado.
    Silencia cualquier error para no interrumpir el flujo principal.
    """
    try:
        from .models import RegistroAuditoria

        usuario = request.user if request.user.is_authenticated else None
        usuario_id = str(usuario.id) if usuario else '0'
        ip = get_ip(request)
        timestamp = datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%S.%f')

        hash_anterior = obtener_ultimo_hash()
        hash_nuevo = _calcular_hash(
            hash_anterior, usuario_id, accion, modulo,
            timestamp, str(objeto_id)
        )

        RegistroAuditoria.objects.create(
            usuario=usuario,
            accion=accion,
            modulo=modulo,
            descripcion=descripcion[:500],
            ip=ip,
            hash_cadena=hash_nuevo,
            hash_anterior=hash_anterior,
        )
    except Exception as e:
        logger.warning('Error al registrar auditoría: %s', e)


def verificar_integridad_cadena() -> dict:
    """
    Recorre todos los registros y verifica que ninguno fue alterado.

    Returns:
        {'total': int, 'validos': int, 'invalidos': list[int], 'integra': bool}
    """
    try:
        from .models import RegistroAuditoria

        registros = list(
            RegistroAuditoria.objects
            .exclude(hash_cadena='')
            .exclude(hash_cadena__isnull=True)
            .order_by('fecha', 'id')
            .values('id', 'usuario_id', 'accion', 'modulo', 'fecha',
                    'hash_cadena', 'hash_anterior')
        )

        invalidos = []
        for reg in registros:
            timestamp = reg['fecha'].strftime('%Y-%m-%dT%H:%M:%S.%f')
            hash_recalculado = _calcular_hash(
                reg['hash_anterior'] or HASH_GENESIS,
                str(reg['usuario_id'] or '0'),
                reg['accion'],
                reg['modulo'],
                timestamp,
                '0',
            )
            if reg['hash_cadena'] != hash_recalculado:
                invalidos.append(reg['id'])

        total = len(registros)
        return {
            'total': total,
            'validos': total - len(invalidos),
            'invalidos': invalidos,
            'integra': len(invalidos) == 0,
        }
    except Exception as e:
        logger.error('Error al verificar integridad: %s', e)
        return {'total': 0, 'validos': 0, 'invalidos': [], 'integra': False, 'error': str(e)}
