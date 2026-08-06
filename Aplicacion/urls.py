from django.urls import path
from . import views
from django.contrib.auth import views as auth_views

app_name = 'Aplicacion'

urlpatterns = [
    path('', views.index, name='index'),
    path('login/', views.CustomLoginView.as_view(template_name='registration/login.html'), name='login'),
    path('register/', views.register, name='register'),
    path('logout/', views.custom_logout, name='logout'),

    # Descargas & PWA
    path('descargar/chrome/', views.descargar_chrome, name='descargar_chrome'),
    path('descargar/<str:plataforma>/', views.descargar_app, name='descargar_app'),
    path('manifest.json', views.pwa_manifest, name='pwa_manifest'),
    path('sw.js', views.service_worker, name='service_worker'),

    # Dashboard
    path('dashboard/', views.dashboard, name='dashboard'),

    # Auditorias
    path('auditorias/', views.AuditoriaListView.as_view(), name='auditorias_lista'),
    path('auditorias/nueva/', views.auditoria_create, name='auditorias_create'),
    path('auditorias/<int:pk>/editar/', views.auditoria_update, name='auditorias_update'),
    path('auditorias/<int:pk>/eliminar/', views.auditoria_delete, name='auditorias_delete'),
    path('auditorias/<int:pk>/', views.auditoria_detail, name='auditorias_detail'),
    path('auditorias/calendario/', views.auditoria_calendar, name='auditorias_calendario'),
    path('auditorias/calendario/api/', views.auditoria_calendar_api, name='auditorias_calendario_api'),

    # Auditores
    path('auditores/', views.AuditorListView.as_view(), name='auditores_lista'),
    path('auditores/nuevo/', views.auditor_create, name='auditores_create'),
    path('auditores/<int:pk>/editar/', views.auditor_update, name='auditores_update'),
    path('auditores/<int:pk>/eliminar/', views.auditor_delete, name='auditores_delete'),

    # Normativas
    path('normativas/', views.NormativaListView.as_view(), name='normativas_lista'),
    path('normativas/nueva/', views.normativa_create, name='normativas_create'),
    path('normativas/<int:pk>/editar/', views.normativa_update, name='normativas_update'),
    path('normativas/<int:pk>/eliminar/', views.normativa_delete, name='normativas_delete'),

    # Hallazgos
    path('hallazgos/', views.HallazgoListView.as_view(), name='hallazgos_lista'),
    path('hallazgos/nuevo/', views.hallazgo_create, name='hallazgos_create'),
    path('hallazgos/<int:pk>/editar/', views.hallazgo_update, name='hallazgos_update'),
    path('hallazgos/<int:pk>/eliminar/', views.hallazgo_delete, name='hallazgos_delete'),
    path('hallazgos/matriz-riesgos/', views.matriz_riesgos, name='matriz_riesgos'),
    path('hallazgos/matriz-riesgos/api/', views.matriz_riesgos_api, name='matriz_riesgos_api'),
    path('hallazgos/tipificar/api/', views.tipificar_hallazgo_api, name='tipificar_api'),

    # Planes de Accion
    path('planes/', views.PlanAccionListView.as_view(), name='planes_lista'),
    path('planes/nuevo/', views.plan_create, name='planes_create'),
    path('planes/<int:pk>/editar/', views.plan_update, name='planes_update'),
    path('planes/<int:pk>/eliminar/', views.plan_delete, name='planes_delete'),

    # Evidencias
    path('evidencias/', views.EvidenciaListView.as_view(), name='evidencias_lista'),
    path('evidencias/subir/', views.evidencia_create, name='evidencias_create'),
    path('evidencias/<int:pk>/eliminar/', views.evidencia_delete, name='evidencias_delete'),

    # Reportes
    path('reportes/', views.reportes, name='reportes'),
    path('reportes/exportar-excel/<str:tipo>/', views.exportar_excel, name='exportar_excel'),
    path('reportes/reenviar/<str:tipo>/', views.reenviar_reporte, name='reenviar_reporte'),

    # Tour guiado
    path('tour-externo/<int:auditoria_id>/', views.tour_externo, name='tour_externo'),

    # QR
    path('qr/<str:modelo>/<int:pk>/', views.generar_qr, name='generar_qr'),
]
