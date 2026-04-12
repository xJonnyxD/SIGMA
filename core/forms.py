# core/forms.py
from django import forms
from django.conf import settings
from .models import Entrega, UnidadOrganizativa, Colaborador

# Límite de 10 MB por archivo
MAX_UPLOAD_SIZE = getattr(settings, 'MAX_UPLOAD_SIZE', 10 * 1024 * 1024)


class EntregaForm(forms.ModelForm):
    """Formulario para que las áreas suban sus entregas"""

    class Meta:
        model = Entrega
        fields = [
            'nombre_informe',
            'unidad',
            'colaborador_responsable',
            'fecha_inicio',
            'fecha_fin',
            'periodicidad',
            'archivo_adjunto',
            'observaciones',
            'visibilidad',
        ]
        widgets = {
            'fecha_inicio': forms.DateInput(attrs={'type': 'date'}),
            'fecha_fin': forms.DateInput(attrs={'type': 'date'}),
            'observaciones': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        # Si es un colaborador, filtrar solo su unidad
        if user and hasattr(user, 'colaborador'):
            unidad = getattr(user.colaborador, 'unidad', None)
            if unidad is not None:
                self.fields['unidad'].queryset = UnidadOrganizativa.objects.filter(
                    id=unidad.id
                )
                self.fields['colaborador_responsable'].queryset = Colaborador.objects.filter(
                    unidad=unidad
                )
                self.fields['colaborador_responsable'].initial = user.colaborador
            else:
                # Colaborador sin unidad: queryset vacío para evitar selección arbitraria
                self.fields['unidad'].queryset = UnidadOrganizativa.objects.none()
                self.fields['colaborador_responsable'].queryset = Colaborador.objects.none()

    def clean_archivo_adjunto(self):
        archivo = self.cleaned_data.get('archivo_adjunto')
        if archivo and hasattr(archivo, 'size'):
            if archivo.size > MAX_UPLOAD_SIZE:
                limite_mb = MAX_UPLOAD_SIZE // (1024 * 1024)
                raise forms.ValidationError(
                    f'El archivo supera el límite permitido de {limite_mb} MB.'
                )
        return archivo
            