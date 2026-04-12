from django import template

register = template.Library()


@register.filter
def get_range(value):
    """Devuelve range(value) para usar en plantillas."""
    try:
        return range(int(value))
    except (TypeError, ValueError):
        return range(0)


@register.filter
def get_item(dictionary, key):
    """Accede a un diccionario con una clave variable."""
    return dictionary.get(key, [])
