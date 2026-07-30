from django.contrib import admin
from .models import Normativa, Auditor, Auditoria, Hallazgo, PlanAccion, Evidencia

@admin.register(Normativa)
class NormativaAdmin(admin.ModelAdmin):
    list_display = ['codigo', 'titulo', 'fecha_emision', 'activa']
    list_filter = ['activa']
    search_fields = ['codigo', 'titulo']

@admin.register(Auditor)
class AuditorAdmin(admin.ModelAdmin):
    list_display = ['nombres', 'apellidos', 'email', 'especialidad', 'activo']
    list_filter = ['activo']
    search_fields = ['nombres', 'apellidos', 'email']

@admin.register(Auditoria)
class AuditoriaAdmin(admin.ModelAdmin):
    list_display = ['codigo', 'titulo', 'tipo', 'estado', 'fecha_inicio', 'fecha_fin', 'auditor_lider']
    list_filter = ['tipo', 'estado', 'year', 'trimestre']
    search_fields = ['codigo', 'titulo']
    filter_horizontal = ['equipo_auditores', 'auditados']

@admin.register(Hallazgo)
class HallazgoAdmin(admin.ModelAdmin):
    list_display = ['codigo', 'auditoria', 'tipo', 'nivel_riesgo', 'impacto', 'probabilidad']
    list_filter = ['tipo', 'nivel_riesgo']
    search_fields = ['codigo', 'descripcion']

@admin.register(PlanAccion)
class PlanAccionAdmin(admin.ModelAdmin):
    list_display = ['codigo', 'hallazgo', 'estado', 'porcentaje_avance', 'fecha_inicio', 'fecha_fin', 'responsable']
    list_filter = ['estado']
    search_fields = ['codigo', 'descripcion']

@admin.register(Evidencia)
class EvidenciaAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'hallazgo', 'plan_accion', 'fecha_subida', 'usuario_subio']
    list_filter = ['fecha_subida']
    search_fields = ['nombre', 'descripcion']
