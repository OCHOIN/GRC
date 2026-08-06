import json
import csv
import io
import base64
import os
import resend
import qrcode

from datetime import datetime, date
from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse_lazy, reverse
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView
from django.contrib.auth import logout
from django.contrib.auth.views import LoginView
from django.contrib.auth.models import User, Group
from django.contrib import messages
from django.http import JsonResponse, HttpResponse, FileResponse
from django.db.models import Count, Q, Avg
from django.conf import settings

from .models import Normativa, Auditor, Auditoria, Hallazgo, PlanAccion, Evidencia


# Admin access helper
def admin_required(view_func):
    """Decorator to restrict view to admin group users."""
    @login_required
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.groups.filter(name='Administrador').exists():
            messages.error(request, 'Acceso denegado: sólo administradores.')
            return redirect('Aplicacion:dashboard')
        return view_func(request, *args, **kwargs)
    return _wrapped_view

from django.db.models import Count, Q, Avg
from django.core.mail import send_mail, EmailMessage
from django.conf import settings
from .models import Normativa, Auditor, Auditoria, Hallazgo, PlanAccion, Evidencia

# ─── Helpers & SMTP ───────────────────────────────────────
def is_admin(user):
    return user.is_authenticated and user.groups.filter(name='Administrador').exists()

def is_auditor(user):
    return user.is_authenticated and user.groups.filter(name='Auditor').exists()

def is_responsable(user):
    return user.is_authenticated and user.groups.filter(name='Responsable').exists()

def filter_by_role(qs, model, user):
    if is_admin(user):
        return qs
    if is_auditor(user):
        if model == Auditoria:
            return qs.filter(Q(auditor_lider__user=user) | Q(equipo_auditores__user=user)).distinct()
        if model == Hallazgo:
            return qs.filter(Q(auditoria__auditor_lider__user=user) | Q(auditoria__equipo_auditores__user=user)).distinct()
        if model == PlanAccion:
            return qs.filter(Q(hallazgo__auditoria__auditor_lider__user=user) | Q(hallazgo__auditoria__equipo_auditores__user=user)).distinct()
        if model == Evidencia:
            return qs.filter(
                Q(plan_accion__hallazgo__auditoria__auditor_lider__user=user) |
                Q(plan_accion__hallazgo__auditoria__equipo_auditores__user=user) |
                Q(hallazgo__auditoria__auditor_lider__user=user) |
                Q(hallazgo__auditoria__equipo_auditores__user=user)
            ).distinct()
    if is_responsable(user):
        if model == Auditoria:
            return qs.filter(auditados=user)
        if model == Hallazgo:
            return qs.filter(auditado=user)
        if model == PlanAccion:
            return qs.filter(responsable=user)
        if model == Evidencia:
            return qs.filter(Q(plan_accion__responsable=user) | Q(hallazgo__auditado=user)).distinct()
    return qs.none()

def get_obj_or_404_filtered(model, user, **kwargs):
    qs = filter_by_role(model.objects.all(), model, user)
    return get_object_or_404(qs, **kwargs)

def custom_logout(request):
    logout(request)
    return redirect('Aplicacion:login')

def index(request):
    if request.user.is_authenticated:
        if is_admin(request.user):
            return redirect('Aplicacion:dashboard')
        return redirect('Aplicacion:auditorias_lista')
    return render(request, 'index.html')


# ─── Descargas & PWA ─────────────────────────────────────
PLATAFORMAS_DESCARGAS = {
    'android': ('GRC-Audit-Android.apk', 'application/vnd.android.package-archive'),
    'windows': ('GRC-Audit-Windows.exe', 'application/octet-stream'),
    'linux':   ('GRC-Audit-Fedora.rpm', 'application/x-rpm'),
}


def descargar_app(request, plataforma):
    """Sirve el instalador de la plataforma elegida sin interrumpir la sesion."""
    datos = PLATAFORMAS_DESCARGAS.get(plataforma)
    if not datos:
        return HttpResponse('Plataforma no soportada.', status=404)
    nombre, content_type = datos
    ruta = os.path.join(settings.MEDIA_ROOT, 'descargas', nombre)
    if not os.path.exists(ruta):
        return HttpResponse('El instalador aún no está disponible.', status=404)
    respuesta = FileResponse(
        open(ruta, 'rb'),
        content_type=content_type,
        as_attachment=True,
        filename=nombre,
    )
    return respuesta


def descargar_chrome(request):
    """Genera un acceso directo que abre GRC Audit en su propia ventana desde Chrome."""
    tipo = request.GET.get('tipo', 'linux')
    url = request.build_absolute_uri('/').rstrip('/')
    if tipo == 'windows':
        nombre = 'GRC-Audit-Chrome.url'
        contenido = '[InternetShortcut]\r\nURL=%s/\r\n' % url
        content_type = 'application/octet-stream'
    elif tipo == 'mac':
        nombre = 'GRC-Audit-Chrome.webloc'
        contenido = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
            '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
            '<plist version="1.0"><dict>\n'
            '<key>URL</key><string>%s/</string>\n'
            '</dict></plist>\n' % url
        )
        content_type = 'application/xml'
    else:
        nombre = 'GRC-Audit-Chrome.desktop'
        contenido = (
            '[Desktop Entry]\n'
            'Type=Application\n'
            'Name=GRC Audit\n'
            'GenericName=Plataforma GRC\n'
            'Comment=Plataforma de Auditoria y Cumplimiento Normativo\n'
            "Exec=sh -c \"google-chrome --app='%s/' 2>/dev/null || "
            "chromium --app='%s/' 2>/dev/null || xdg-open '%s/'\"\n"
            'Icon=grc-audit\n'
            'Terminal=false\n'
            'StartupNotify=true\n'
            'Categories=Office;Finance;ProjectManagement;\n' % (url, url, url)
        )
        content_type = 'application/x-desktop'
    respuesta = HttpResponse(contenido, content_type=content_type)
    respuesta['Content-Disposition'] = 'attachment; filename="%s"' % nombre
    return respuesta


def pwa_manifest(request):
    manifest = {
        "name": "GRC Audit - Plataforma de Auditoría y Cumplimiento",
        "short_name": "GRC Audit",
        "description": "Gestión de auditorías, riesgos, hallazgos y planes de acción.",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#182a4e",
        "theme_color": "#182a4e",
        "orientation": "portrait-primary",
        "lang": "es",
        "icons": [
            {"src": "/static/img/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "/static/img/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    }
    return JsonResponse(manifest)


def service_worker(request):
    contenido = """const CACHE = 'grc-audit-v1';
const URLS = ['/', '/static/style.css'];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(URLS)));
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  event.respondWith(
    fetch(event.request)
      .then((resp) => {
        const copy = resp.clone();
        caches.open(CACHE).then((cache) => cache.put(event.request, copy));
        return resp;
      })
      .catch(() => caches.match(event.request))
  );
});
"""
    return HttpResponse(contenido, content_type='application/javascript; charset=utf-8')

def enviar_notificacion(asunto, mensaje, destinatarios):
    destinatarios = [correo for correo in destinatarios if correo]

    if not destinatarios:
        return False

    resend_api_key = getattr(settings, "RESEND_API_KEY", None)
    remitente = getattr(
        settings,
        "RESEND_FROM_EMAIL",
        "Sistema GRC <onboarding@resend.dev>"
    )

    if not resend_api_key:
        print("Error Resend: no se ha configurado RESEND_API_KEY")
        return False

    try:
        resend.api_key = resend_api_key

        resend.Emails.send({
            "from": remitente,
            "to": destinatarios,
            "subject": asunto,
            "text": mensaje,
        })

        return True

    except Exception as error:
        print(f"Error Resend: {error}")
        return False

# ─── Registro de Usuarios ─────────────────────────────────
def register(request):
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        role = request.POST.get('role', 'Responsable')

        if User.objects.filter(username=username).exists():
            messages.error(request, 'El nombre de usuario ya está registrado.')
            return render(request, 'registration/register.html')

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name
        )

        group, _ = Group.objects.get_or_create(name=role)
        user.groups.add(group)

        if role == 'Auditor':
            Auditor.objects.create(
                user=user,
                nombres=first_name or username,
                apellidos=last_name or '',
                email=email,
                especialidad='General',
                activo=True
            )

        messages.success(request, f'Usuario {username} registrado correctamente como {role}. Por favor inicia sesión.')

        if request.user.is_authenticated:
            return redirect('Aplicacion:dashboard')
        return redirect('Aplicacion:login')

    return render(request, 'registration/register.html')

# ─── Custom Login ─────────────────────────────────────────
class CustomLoginView(LoginView):
    def form_valid(self, form):
        response = super().form_valid(form)
        self.request.session['show_tour_prompt'] = True
        return response

# ─── Dashboard ────────────────────────────────────────────
@login_required
def dashboard(request):
    if not is_admin(request.user):
        messages.error(request, 'Acceso denegado: sólo administradores.')
        return redirect('Aplicacion:index')
    user = request.user
    base_auditorias = filter_by_role(Auditoria.objects.all(), Auditoria, user)
    base_hallazgos = filter_by_role(Hallazgo.objects.all(), Hallazgo, user)
    base_planes = filter_by_role(PlanAccion.objects.all(), PlanAccion, user)

    total_auditorias = base_auditorias.count()
    total_hallazgos = base_hallazgos.count()
    total_planes = base_planes.count()
    pendientes = base_planes.filter(estado='pendiente').count()
    en_progreso = base_planes.filter(estado='en_progreso').count()
    completadas = base_planes.filter(estado='completada').count()
    atrasadas = base_planes.filter(estado='atrasada').count()

    pct_cumplimiento = round((completadas / total_planes * 100), 1) if total_planes > 0 else 0

    hallazgos_por_riesgo = list(base_hallazgos.values('nivel_riesgo').annotate(total=Count('id')))
    auditorias_por_estado = list(base_auditorias.values('estado').annotate(total=Count('id')))

    heatmap_data = []
    for i in range(1, 6):
        row = []
        for j in range(1, 6):
            count = base_hallazgos.filter(impacto=i, probabilidad=j).count()
            row.append(count)
        heatmap_data.append(row)

    show_tour = request.session.pop('show_tour_prompt', False)

    ctx = {
        'total_auditorias': total_auditorias,
        'total_hallazgos': total_hallazgos,
        'total_planes': total_planes,
        'pendientes': pendientes,
        'en_progreso': en_progreso,
        'completadas': completadas,
        'atrasadas': atrasadas,
        'pct_cumplimiento': pct_cumplimiento,
        'hallazgos_por_riesgo': hallazgos_por_riesgo,
        'auditorias_por_estado': auditorias_por_estado,
        'heatmap_data': json.dumps(heatmap_data),
        'show_tour_prompt': show_tour,
    }
    return render(request, 'dashboard.html', ctx)

# ─── Auditorias CRUD ─────────────────────────────────────
class AuditoriaListView(LoginRequiredMixin, ListView):
    model = Auditoria
    template_name = 'auditorias/lista.html'
    context_object_name = 'auditorias'
    paginate_by = 50

    def get_queryset(self):
        qs = Auditoria.objects.all().order_by('-fecha_inicio')
        qs = filter_by_role(qs, Auditoria, self.request.user)
        t = self.request.GET.get('tipo')
        e = self.request.GET.get('estado')
        y = self.request.GET.get('year')
        if t: qs = qs.filter(tipo=t)
        if e: qs = qs.filter(estado=e)
        if y: qs = qs.filter(year=y)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['tipos'] = Auditoria.TIPO_CHOICES
        ctx['estados'] = Auditoria.ESTADO_CHOICES
        ctx['years'] = range(2023, 2028)
        return ctx

@login_required
def auditoria_create(request):
    if is_responsable(request.user):
        messages.error(request, 'No tienes permiso para crear auditorías.')
        return redirect('Aplicacion:index')
    if request.method == 'POST':
        codigo = request.POST['codigo']
        titulo = request.POST['titulo']
        tipo = request.POST['tipo']
        alcance = request.POST.get('alcance', '')
        objetivo = request.POST.get('objetivo', '')
        fecha_inicio = request.POST['fecha_inicio']
        fecha_fin = request.POST['fecha_fin']
        estado = request.POST.get('estado', 'planificada')
        norma_id = request.POST.get('norma') or None
        auditor_lider_id = request.POST.get('auditor_lider') or None
        
        dt_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d')
        if is_auditor(request.user) and not auditor_lider_id:
            perfil = Auditor.objects.filter(user=request.user).first()
            if perfil:
                auditor_lider_id = perfil.id
        a = Auditoria.objects.create(
            codigo=codigo, titulo=titulo, tipo=tipo, alcance=alcance,
            objetivo=objetivo, fecha_inicio=fecha_inicio, fecha_fin=fecha_fin,
            estado=estado, norma_id=norma_id, auditor_lider_id=auditor_lider_id,
            year=dt_inicio.year, trimestre=(dt_inicio.month-1)//3+1
        )
        if is_auditor(request.user):
            perfil = Auditor.objects.filter(user=request.user).first()
            if perfil and perfil not in a.equipo_auditores.all():
                a.equipo_auditores.add(perfil)
        elif is_responsable(request.user):
            a.auditados.add(request.user)
        if request.POST.getlist('equipo'):
            a.equipo_auditores.set(request.POST.getlist('equipo'))
            
        messages.success(request, f'Auditoría {a.codigo} creada exitosamente.')
        return redirect('Aplicacion:auditorias_lista')
        
    normativas = Normativa.objects.filter(activa=True)
    auditores = Auditor.objects.filter(activo=True)
    return render(request, 'auditorias/form.html', {
        'normativas': normativas, 'auditores': auditores, 'accion': 'Nueva'
    })

@login_required
def auditoria_update(request, pk):
    if is_responsable(request.user):
        messages.error(request, 'No tienes permiso para editar auditorías.')
        return redirect('Aplicacion:index')
    a = get_obj_or_404_filtered(Auditoria, request.user, pk=pk)
    if request.method == 'POST':
        a.codigo = request.POST['codigo']
        a.titulo = request.POST['titulo']
        a.tipo = request.POST['tipo']
        a.alcance = request.POST.get('alcance', '')
        a.objetivo = request.POST.get('objetivo', '')
        a.fecha_inicio = request.POST['fecha_inicio']
        a.fecha_fin = request.POST['fecha_fin']
        a.estado = request.POST.get('estado', 'planificada')
        a.norma_id = request.POST.get('norma') or None
        a.auditor_lider_id = request.POST.get('auditor_lider') or None
        dt_inicio = datetime.strptime(request.POST['fecha_inicio'], '%Y-%m-%d')
        a.year = dt_inicio.year
        a.trimestre = (dt_inicio.month-1)//3+1
        a.save()
        if request.POST.getlist('equipo'):
            a.equipo_auditores.set(request.POST.getlist('equipo'))
        messages.success(request, f'Auditoría {a.codigo} actualizada.')
        return redirect('Aplicacion:auditorias_lista')
    normativas = Normativa.objects.filter(activa=True)
    auditores = Auditor.objects.filter(activo=True)
    return render(request, 'auditorias/form.html', {
        'obj': a, 'normativas': normativas, 'auditores': auditores, 'accion': 'Editar'
    })

@login_required
def auditoria_delete(request, pk):
    if is_responsable(request.user):
        messages.error(request, 'No tienes permiso para eliminar auditorías.')
        return redirect('Aplicacion:index')
    a = get_obj_or_404_filtered(Auditoria, request.user, pk=pk)
    cod = a.codigo
    a.delete()
    messages.success(request, f'Auditoría {cod} eliminada.')
    return redirect('Aplicacion:auditorias_lista')

@login_required
def auditoria_detail(request, pk):
    a = get_obj_or_404_filtered(Auditoria, request.user, pk=pk)
    hallazgos = filter_by_role(a.hallazgos.all(), Hallazgo, request.user)
    planes = PlanAccion.objects.filter(hallazgo__auditoria=a)
    planes = filter_by_role(planes, PlanAccion, request.user)
    return render(request, 'auditorias/detalle.html', {
        'obj': a, 'hallazgos_filtrados': hallazgos, 'planes_filtrados': planes
    })

@login_required
def auditoria_calendar(request):
    return render(request, 'auditorias/calendario.html')

@login_required
def auditoria_calendar_api(request):
    eventos = []
    qs = filter_by_role(Auditoria.objects.all(), Auditoria, request.user)
    for a in qs:
        color = '#28a745' if a.tipo == 'interna' else '#17a2b8'
        if a.estado == 'finalizada':
            color = '#6c757d'
        elif a.estado == 'cancelada':
            color = '#dc3545'
            
        eventos.append({
            'id': a.id,
            'title': f'[{a.tipo.upper()}] {a.codigo}: {a.titulo}',
            'start': a.fecha_inicio.strftime('%Y-%m-%d'),
            'end': a.fecha_fin.strftime('%Y-%m-%d'),
            'color': color,
            'url': reverse('Aplicacion:auditorias_detail', args=[a.id]),
        })
    return JsonResponse(eventos, safe=False)

# ─── Auditores CRUD ──────────────────────────────────────
class AdminRequiredMixin(LoginRequiredMixin):
    """Mixin that allows only users in the *Administrador* group."""
    def dispatch(self, request, *args, **kwargs):
        if not request.user.groups.filter(name='Administrador').exists():
            messages.error(request, 'Acceso denegado: sólo administradores.')
            return redirect('Aplicacion:dashboard')
        return super().dispatch(request, *args, **kwargs)

class AuditorListView(AdminRequiredMixin, ListView):
    model = Auditor
    template_name = 'auditores/lista.html'
    context_object_name = 'auditores'
    paginate_by = 50

@login_required
@admin_required
def auditor_create(request):
    if request.method == 'POST':
        Auditor.objects.create(
            nombres=request.POST['nombres'], apellidos=request.POST['apellidos'],
            email=request.POST['email'], telefono=request.POST.get('telefono', ''),
            especialidad=request.POST.get('especialidad', ''),
            certificaciones=request.POST.get('certificaciones', ''),
        )
        messages.success(request, 'Auditor registrado exitosamente.')
        return redirect('Aplicacion:auditores_lista')
    return render(request, 'auditores/form.html', {'accion': 'Nuevo'})

@login_required
@admin_required
def auditor_update(request, pk):
    a = get_object_or_404(Auditor, pk=pk)
    if request.method == 'POST':
        a.nombres = request.POST['nombres']
        a.apellidos = request.POST['apellidos']
        a.email = request.POST['email']
        a.telefono = request.POST.get('telefono', '')
        a.especialidad = request.POST.get('especialidad', '')
        a.certificaciones = request.POST.get('certificaciones', '')
        a.activo = request.POST.get('activo') == 'on'
        a.save()
        messages.success(request, 'Auditor actualizado.')
        return redirect('Aplicacion:auditores_lista')
    return render(request, 'auditores/form.html', {'obj': a, 'accion': 'Editar'})

@login_required
@admin_required
def auditor_delete(request, pk):
    get_object_or_404(Auditor, pk=pk).delete()
    messages.success(request, 'Auditor eliminado.')
    return redirect('Aplicacion:auditores_lista')

# ─── Normativas CRUD ─────────────────────────────────────
class NormativaListView(LoginRequiredMixin, ListView):
    model = Normativa
    template_name = 'normativas/lista.html'
    context_object_name = 'normativas'
    paginate_by = 50

@login_required
def normativa_create(request):
    if not is_admin(request.user) and not is_auditor(request.user):
        messages.error(request, 'No tienes permiso para crear normativas.')
        return redirect('Aplicacion:index')
    if request.method == 'POST':
        Normativa.objects.create(
            codigo=request.POST['codigo'], titulo=request.POST['titulo'],
            descripcion=request.POST.get('descripcion', ''),
            fecha_emision=request.POST['fecha_emision'],
            fecha_vencimiento=request.POST.get('fecha_vencimiento') or None,
            archivo=request.FILES.get('archivo'),
        )
        messages.success(request, 'Normativa creada exitosamente.')
        return redirect('Aplicacion:normativas_lista')
    return render(request, 'normativas/form.html', {'accion': 'Nueva'})

@login_required
def normativa_update(request, pk):
    if not is_admin(request.user) and not is_auditor(request.user):
        messages.error(request, 'No tienes permiso para editar normativas.')
        return redirect('Aplicacion:index')
    n = get_object_or_404(Normativa, pk=pk)
    if request.method == 'POST':
        n.codigo = request.POST['codigo']
        n.titulo = request.POST['titulo']
        n.descripcion = request.POST.get('descripcion', '')
        n.fecha_emision = request.POST['fecha_emision']
        n.fecha_vencimiento = request.POST.get('fecha_vencimiento') or None
        if request.FILES.get('archivo'):
            n.archivo = request.FILES['archivo']
        n.activa = request.POST.get('activa') == 'on'
        n.save()
        messages.success(request, 'Normativa actualizada.')
        return redirect('Aplicacion:normativas_lista')
    return render(request, 'normativas/form.html', {'obj': n, 'accion': 'Editar'})

@login_required
def normativa_delete(request, pk):
    if not is_admin(request.user):
        messages.error(request, 'No tienes permiso para eliminar normativas.')
        return redirect('Aplicacion:index')
    get_object_or_404(Normativa, pk=pk).delete()
    messages.success(request, 'Normativa eliminada.')
    return redirect('Aplicacion:normativas_lista')

# ─── Hallazgos CRUD ──────────────────────────────────────
class HallazgoListView(LoginRequiredMixin, ListView):
    model = Hallazgo
    template_name = 'hallazgos/lista.html'
    context_object_name = 'hallazgos'
    paginate_by = 50

    def get_queryset(self):
        qs = Hallazgo.objects.all().order_by('-fecha_identificacion')
        qs = filter_by_role(qs, Hallazgo, self.request.user)
        t = self.request.GET.get('tipo')
        r = self.request.GET.get('nivel_riesgo')
        if t: qs = qs.filter(tipo=t)
        if r: qs = qs.filter(nivel_riesgo=r)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['tipos'] = Hallazgo.TIPO_CHOICES
        ctx['niveles'] = Hallazgo.NIVEL_RIESGO_CHOICES
        return ctx

@login_required
def hallazgo_create(request):
    if is_responsable(request.user):
        messages.error(request, 'No tienes permiso para crear hallazgos.')
        return redirect('Aplicacion:index')
    if request.method == 'POST':
        auditado_id = request.POST.get('auditado') or None
        h = Hallazgo.objects.create(
            codigo=request.POST['codigo'],
            auditoria_id=request.POST['auditoria'],
            descripcion=request.POST['descripcion'],
            tipo=request.POST['tipo'],
            requisito_incumplido=request.POST.get('requisito_incumplido', ''),
            impacto=int(request.POST['impacto']),
            probabilidad=int(request.POST['probabilidad']),
            evidencia_objetiva=request.POST.get('evidencia_objetiva', ''),
            auditado_id=auditado_id,
        )
        
        if h.auditado and h.auditado.email:
            enviar_notificacion(
                asunto=f"[GRC] Nuevo Hallazgo Asignado: {h.codigo}",
                mensaje=f"Se ha registrado el hallazgo {h.codigo} ({h.get_tipo_display()}) en la auditoría {h.auditoria.codigo}.\nDescripción: {h.descripcion}\nNivel de Riesgo: {h.nivel_riesgo.upper()}",
                destinatarios=[h.auditado.email]
            )

        messages.success(request, f'Hallazgo {h.codigo} creado. Nivel de riesgo calculado: {h.nivel_riesgo.upper()}')
        return redirect('Aplicacion:hallazgos_lista')
        
    return render(request, 'hallazgos/form.html', {
        'auditorias': filter_by_role(Auditoria.objects.all(), Auditoria, request.user),
        'usuarios': User.objects.all(),
        'accion': 'Nuevo',
    })

@login_required
def hallazgo_update(request, pk):
    if is_responsable(request.user):
        messages.error(request, 'No tienes permiso para editar hallazgos.')
        return redirect('Aplicacion:index')
    h = get_obj_or_404_filtered(Hallazgo, request.user, pk=pk)
    if request.method == 'POST':
        h.codigo = request.POST['codigo']
        h.auditoria_id = request.POST['auditoria']
        h.descripcion = request.POST['descripcion']
        h.tipo = request.POST['tipo']
        h.requisito_incumplido = request.POST.get('requisito_incumplido', '')
        h.impacto = int(request.POST['impacto'])
        h.probabilidad = int(request.POST['probabilidad'])
        h.evidencia_objetiva = request.POST.get('evidencia_objetiva', '')
        h.auditado_id = request.POST.get('auditado') or None
        h.save()
        messages.success(request, f'Hallazgo {h.codigo} actualizado.')
        return redirect('Aplicacion:hallazgos_lista')
    return render(request, 'hallazgos/form.html', {
        'obj': h, 
        'auditorias': filter_by_role(Auditoria.objects.all(), Auditoria, request.user),
        'usuarios': User.objects.all(),
        'accion': 'Editar',
    })

@login_required
def hallazgo_delete(request, pk):
    if is_responsable(request.user):
        messages.error(request, 'No tienes permiso para eliminar hallazgos.')
        return redirect('Aplicacion:index')
    get_obj_or_404_filtered(Hallazgo, request.user, pk=pk).delete()
    messages.success(request, 'Hallazgo eliminado.')
    return redirect('Aplicacion:hallazgos_lista')

@login_required
def matriz_riesgos(request):
    hallazgos = filter_by_role(Hallazgo.objects.all(), Hallazgo, request.user)
    return render(request, 'hallazgos/matriz_riesgos.html', {'hallazgos': hallazgos})

@login_required
def matriz_riesgos_api(request):
    if request.method == 'POST':
        if is_responsable(request.user):
            return JsonResponse({'status': 'error', 'message': 'No tienes permiso para modificar la matriz de riesgos.'}, status=403)
        try:
            data = json.loads(request.body)
            h = get_obj_or_404_filtered(Hallazgo, request.user, pk=data['id'])
            h.impacto = int(data['impacto'])
            h.probabilidad = int(data['probabilidad'])
            h.save()
            return JsonResponse({'status': 'ok', 'nivel_riesgo': h.nivel_riesgo})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
            
    data = []
    for h in filter_by_role(Hallazgo.objects.all(), Hallazgo, request.user):
        data.append({
            'id': h.id,
            'codigo': h.codigo,
            'descripcion': h.descripcion[:60],
            'tipo': h.get_tipo_display(),
            'impacto': h.impacto,
            'probabilidad': h.probabilidad,
            'nivel_riesgo': h.nivel_riesgo,
        })
    return JsonResponse(data, safe=False)


# ─── Tipificación rápida de Hallazgos (Hotkeys.js) ───────
@login_required
def tipificar_hallazgo_api(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            h = get_obj_or_404_filtered(Hallazgo, request.user, pk=data['id'])
            if 'tipo' in data:
                h.tipo = data['tipo']
            if 'nivel_riesgo' in data:
                h.nivel_riesgo = data['nivel_riesgo']
            if 'impacto' in data:
                h.impacto = int(data['impacto'])
            if 'probabilidad' in data:
                h.probabilidad = int(data['probabilidad'])
            h.save()
            return JsonResponse({
                'status': 'ok',
                'id': h.id,
                'tipo': h.get_tipo_display(),
                'nivel_riesgo': h.nivel_riesgo,
                'impacto': h.impacto,
                'probabilidad': h.probabilidad
            })
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
    return JsonResponse({'status': 'error', 'message': 'Método no permitido'}, status=405)


# ─── Planes de Accion CRUD ───────────────────────────────
class PlanAccionListView(LoginRequiredMixin, ListView):
    model = PlanAccion
    template_name = 'planes/lista.html'
    context_object_name = 'planes'
    paginate_by = 50

    def get_queryset(self):
        qs = PlanAccion.objects.all().order_by('-fecha_inicio')
        qs = filter_by_role(qs, PlanAccion, self.request.user)
        e = self.request.GET.get('estado')
        if e: qs = qs.filter(estado=e)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['estados'] = PlanAccion.ESTADO_CHOICES
        return ctx

@login_required
def plan_create(request):
    if is_responsable(request.user):
        messages.error(request, 'No tienes permiso para crear planes de acción.')
        return redirect('Aplicacion:index')
    if request.method == 'POST':
        responsable_id = request.POST.get('responsable') or None
        p = PlanAccion.objects.create(
            codigo=request.POST['codigo'],
            hallazgo_id=request.POST['hallazgo'],
            descripcion=request.POST['descripcion'],
            actividades=request.POST.get('actividades', ''),
            responsable_id=responsable_id,
            fecha_inicio=request.POST['fecha_inicio'],
            fecha_fin=request.POST['fecha_fin'],
            presupuesto=request.POST.get('presupuesto') or None,
            estado=request.POST.get('estado', 'pendiente'),
            porcentaje_avance=int(request.POST.get('porcentaje_avance', 0)),
        )

        if p.responsable and p.responsable.email:
            enviar_notificacion(
                asunto=f"[GRC] Asignación de Plan de Acción: {p.codigo}",
                mensaje=f"Se te ha asignado el Plan de Acción {p.codigo} para el hallazgo {p.hallazgo.codigo}.\nFecha de entrega: {p.fecha_fin}.\nDescripción: {p.descripcion}",
                destinatarios=[p.responsable.email]
            )

        messages.success(request, f'Plan de Acción {p.codigo} creado exitosamente.')
        return redirect('Aplicacion:planes_lista')
    return render(request, 'planes/form.html', {
        'hallazgos': filter_by_role(Hallazgo.objects.all(), Hallazgo, request.user),
        'usuarios': User.objects.all(),
        'accion': 'Nuevo',
    })

@login_required
def plan_update(request, pk):
    if is_responsable(request.user):
        messages.error(request, 'No tienes permiso para editar planes de acción.')
        return redirect('Aplicacion:index')
    p = get_obj_or_404_filtered(PlanAccion, request.user, pk=pk)
    if request.method == 'POST':
        p.codigo = request.POST['codigo']
        p.hallazgo_id = request.POST['hallazgo']
        p.descripcion = request.POST['descripcion']
        p.actividades = request.POST.get('actividades', '')
        p.responsable_id = request.POST.get('responsable') or None
        p.fecha_inicio = request.POST['fecha_inicio']
        p.fecha_fin = request.POST['fecha_fin']
        p.presupuesto = request.POST.get('presupuesto') or None
        p.estado = request.POST.get('estado', 'pendiente')
        p.porcentaje_avance = int(request.POST.get('porcentaje_avance', 0))
        if p.porcentaje_avance >= 100:
            p.estado = 'completada'
            p.fecha_cierre = date.today()
        p.save()
        messages.success(request, f'Plan de Acción {p.codigo} actualizado.')
        return redirect('Aplicacion:planes_lista')
    return render(request, 'planes/form.html', {
        'obj': p, 
        'hallazgos': filter_by_role(Hallazgo.objects.all(), Hallazgo, request.user),
        'usuarios': User.objects.all(),
        'estados': PlanAccion.ESTADO_CHOICES, 
        'accion': 'Editar',
    })

@login_required
def plan_delete(request, pk):
    if is_responsable(request.user):
        messages.error(request, 'No tienes permiso para eliminar planes de acción.')
        return redirect('Aplicacion:index')
    get_obj_or_404_filtered(PlanAccion, request.user, pk=pk).delete()
    messages.success(request, 'Plan de acción eliminado.')
    return redirect('Aplicacion:planes_lista')

# ─── Evidencias CRUD ─────────────────────────────────────
class EvidenciaListView(LoginRequiredMixin, ListView):
    model = Evidencia
    template_name = 'evidencias/lista.html'
    context_object_name = 'evidencias'
    paginate_by = 50

    def get_queryset(self):
        qs = Evidencia.objects.all().order_by('-fecha_subida')
        return filter_by_role(qs, Evidencia, self.request.user)

@login_required
def evidencia_create(request):
    if is_responsable(request.user):
        messages.error(request, 'No tienes permiso para subir evidencias.')
        return redirect('Aplicacion:index')
    if request.method == 'POST':
        Evidencia.objects.create(
            plan_accion_id=request.POST.get('plan_accion') or None,
            hallazgo_id=request.POST.get('hallazgo') or None,
            nombre=request.POST['nombre'],
            descripcion=request.POST.get('descripcion', ''),
            archivo=request.FILES['archivo'],
            usuario_subio=request.user,
        )
        messages.success(request, 'Evidencia subida correctamente.')
        return redirect('Aplicacion:evidencias_lista')
    return render(request, 'evidencias/form.html', {
        'planes': filter_by_role(PlanAccion.objects.all(), PlanAccion, request.user),
        'hallazgos': filter_by_role(Hallazgo.objects.all(), Hallazgo, request.user),
    })

@login_required
def evidencia_delete(request, pk):
    if is_responsable(request.user):
        messages.error(request, 'No tienes permiso para eliminar evidencias.')
        return redirect('Aplicacion:index')
    get_obj_or_404_filtered(Evidencia, request.user, pk=pk).delete()
    messages.success(request, 'Evidencia eliminada.')
    return redirect('Aplicacion:evidencias_lista')

# ─── Reportes ────────────────────────────────────────────
@login_required
def reportes(request):
    if not is_admin(request.user):
        messages.error(request, 'Acceso denegado: sólo administradores.')
        return redirect('Aplicacion:index')
    filtro_estado = request.GET.get('estado', '')
    filtro_tipo = request.GET.get('tipo', '')
    filtro_year = request.GET.get('year', '')
    filtro_riesgo = request.GET.get('riesgo', '')

    planes = filter_by_role(PlanAccion.objects.all().select_related('hallazgo', 'responsable'), PlanAccion, request.user)
    auditorias = filter_by_role(Auditoria.objects.all().select_related('auditor_lider', 'norma'), Auditoria, request.user)
    hallazgos = filter_by_role(Hallazgo.objects.all().select_related('auditoria'), Hallazgo, request.user)

    if filtro_estado:
        planes = planes.filter(estado=filtro_estado)
        auditorias = auditorias.filter(estado=filtro_estado)
    if filtro_tipo:
        auditorias = auditorias.filter(tipo=filtro_tipo)
    if filtro_year:
        auditorias = auditorias.filter(year=int(filtro_year))
    if filtro_riesgo:
        hallazgos = hallazgos.filter(nivel_riesgo=filtro_riesgo)

    total_p = planes.count()
    completados_p = planes.filter(estado='completada').count()
    pct_avance_global = round((completados_p / total_p * 100), 1) if total_p > 0 else 0

    return render(request, 'reportes/reportes.html', {
        'planes': planes, 'auditorias': auditorias, 'hallazgos': hallazgos,
        'pct_avance_global': pct_avance_global,
        'estados_choices': Auditoria.ESTADO_CHOICES,
        'tipos_choices': Auditoria.TIPO_CHOICES,
        'riesgo_choices': Hallazgo.NIVEL_RIESGO_CHOICES,
        'years': range(2023, 2028),
        'filtro_estado': filtro_estado, 'filtro_tipo': filtro_tipo,
        'filtro_year': filtro_year, 'filtro_riesgo': filtro_riesgo,
    })

def generar_excel_bytes(tipo, user=None):
    html = ['<html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:x="urn:schemas-microsoft-com:office:excel" xmlns="http://www.w3.org/TR/REC-html40">']
    html.append('<head><meta charset="utf-8"><style>th { background-color: #1b2a47; color: white; font-weight: bold; border: 1px solid #ccc; text-align: left; } td { border: 1px solid #ccc; padding: 4px; }</style></head><body>')
    html.append('<table border="1">')

    if tipo == 'auditorias':
        html.append('<tr><th>Código</th><th>Título</th><th>Tipo</th><th>Estado</th><th>Fecha Inicio</th><th>Fecha Fin</th><th>Auditor Líder</th></tr>')
        qs = Auditoria.objects.all().select_related('auditor_lider')
        if user: qs = filter_by_role(qs, Auditoria, user)
        for a in qs:
            html.append(f'<tr><td>{a.codigo}</td><td>{a.titulo}</td><td>{a.get_tipo_display()}</td><td>{a.get_estado_display()}</td><td>{a.fecha_inicio}</td><td>{a.fecha_fin}</td><td>{a.auditor_lider or "N/A"}</td></tr>')
    elif tipo == 'hallazgos':
        html.append('<tr><th>Código</th><th>Auditoría</th><th>Tipo</th><th>Nivel Riesgo</th><th>Impacto</th><th>Probabilidad</th><th>Descripción</th></tr>')
        qs = Hallazgo.objects.all().select_related('auditoria')
        if user: qs = filter_by_role(qs, Hallazgo, user)
        for h in qs:
            html.append(f'<tr><td>{h.codigo}</td><td>{h.auditoria.codigo}</td><td>{h.get_tipo_display()}</td><td>{h.nivel_riesgo.upper()}</td><td>{h.impacto}</td><td>{h.probabilidad}</td><td>{h.descripcion}</td></tr>')
    elif tipo == 'planes':
        html.append('<tr><th>Código</th><th>Hallazgo</th><th>Estado</th><th>% Avance</th><th>Fecha Inicio</th><th>Fecha Fin</th><th>Responsable</th></tr>')
        qs = PlanAccion.objects.all().select_related('hallazgo', 'responsable')
        if user: qs = filter_by_role(qs, PlanAccion, user)
        for p in qs:
            html.append(f'<tr><td>{p.codigo}</td><td>{p.hallazgo.codigo}</td><td>{p.get_estado_display()}</td><td>{p.porcentaje_avance}%</td><td>{p.fecha_inicio}</td><td>{p.fecha_fin}</td><td>{p.responsable or "N/A"}</td></tr>')

    html.append('</table></body></html>')
    return "".join(html).encode('utf-8')

@login_required
def exportar_excel(request, tipo):
    content = generar_excel_bytes(tipo, request.user)
    response = HttpResponse(content, content_type='application/vnd.ms-excel; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="reporte_GRC_{tipo}.xls"'
    return response

@login_required
def reenviar_reporte(request, tipo):
    nombres_tipos = {
        "planes": "Planes de Acción y Cumplimiento",
        "auditorias": "Auditorías Consolidadas",
        "hallazgos": "Hallazgos y Riesgos",
    }

    tipo_display = nombres_tipos.get(tipo, tipo.capitalize())

    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        asunto = request.POST.get("asunto", "").strip()
        mensaje = request.POST.get("mensaje", "").strip()

        if not email:
            messages.error(
                request,
                "Debe proporcionar una dirección de correo electrónico válida."
            )

            return render(request, "reportes/reenviar.html", {
                "tipo": tipo,
                "tipo_display": tipo_display,
                "default_mensaje": mensaje,
                "email": email,
                "asunto": asunto,
            })

        if not asunto:
            asunto = f"[GRC] Reporte de {tipo_display} solicitado"

        resend_api_key = getattr(settings, "RESEND_API_KEY", None)

        remitente = getattr(
            settings,
            "RESEND_FROM_EMAIL",
            "Sistema GRC <onboarding@resend.dev>"
        )

        if not resend_api_key:
            messages.error(
                request,
                "No se ha configurado la clave RESEND_API_KEY."
            )
            return redirect("Aplicacion:reportes")

        try:
            excel_bytes = generar_excel_bytes(tipo, request.user)
            filename = f"reporte_GRC_{tipo}.xls"

            cuerpo_correo = (
                f"Estimado(a) usuario(a),\n\n"
                f"Se ha enviado el reporte de "
                f"{tipo_display.upper()} solicitado.\n\n"
                f"--------------------------------------------------\n"
                f"Mensaje de notificación:\n"
                f"{mensaje}\n"
                f"--------------------------------------------------\n\n"
                f"Adjunto encontrará el reporte en formato Excel "
                f"con la información actualizada.\n\n"
                f"Atentamente,\n"
                f"Plataforma GRC - Auditoría y Cumplimiento Normativo"
            )

            archivo_base64 = base64.b64encode(
                excel_bytes
            ).decode("utf-8")

            resend.api_key = resend_api_key

            resend.Emails.send({
                "from": remitente,
                "to": [email],
                "subject": asunto,
                "text": cuerpo_correo,
                "attachments": [
                    {
                        "filename": filename,
                        "content": archivo_base64,
                    }
                ],
            })

            messages.success(
                request,
                "CORREO ENVIADO CORRECTAMENTE"
            )

        except Exception as error:
            print(f"Error al enviar correo con Resend: {error}")

            messages.error(
                request,
                f"SU CORREO NO PUDO SER ENVIADO: {error}"
            )

        return redirect("Aplicacion:reportes")

    default_mensaje = (
        f"SE HA ENVIADO EL REPORTE DE "
        f"{tipo_display.upper()} QUE SE HA SOLICITADO."
    )

    asunto_def = f"[GRC] Reporte de {tipo_display} solicitado"

    return render(request, "reportes/reenviar.html", {
        "tipo": tipo,
        "tipo_display": tipo_display,
        "default_mensaje": default_mensaje,
        "asunto": asunto_def,
        "email": request.user.email if request.user.email else "",
    })

# ─── Tour Guiado ─────────────────────────────────────────
@login_required
def tour_externo(request, auditoria_id):
    auditoria = get_obj_or_404_filtered(Auditoria, request.user, pk=auditoria_id)
    return render(request, 'tour_externo.html', {'auditoria': auditoria})

# ─── Generación de Códigos QR ────────────────────────────
@login_required
def generar_qr(request, modelo, pk):
    obj = None
    titulo = ""
    modelo_lower = str(modelo).lower().strip()
    
    try:
        if modelo_lower in ['auditoria', 'auditorias']:
            obj = get_obj_or_404_filtered(Auditoria, request.user, pk=pk)
            titulo = f"Auditoría: {obj.codigo} - {obj.titulo}"
        elif modelo_lower in ['hallazgo', 'hallazgos']:
            obj = get_obj_or_404_filtered(Hallazgo, request.user, pk=pk)
            titulo = f"Hallazgo: {obj.codigo} - {obj.get_tipo_display()}"
        elif modelo_lower in ['plan', 'plan_accion', 'planes', 'planes_accion']:
            obj = get_obj_or_404_filtered(PlanAccion, request.user, pk=pk)
            desc = (obj.descripcion[:40] + '...') if obj.descripcion and len(obj.descripcion) > 40 else (obj.descripcion or '')
            titulo = f"Plan de Acción: {obj.codigo} - {desc}"
        elif modelo_lower in ['evidencia', 'evidencias']:
            obj = get_obj_or_404_filtered(Evidencia, request.user, pk=pk)
            titulo = f"Evidencia: {obj.nombre}"
        elif modelo_lower in ['normativa', 'normativas']:
            obj = get_object_or_404(Normativa, pk=pk)
            titulo = f"Normativa: {obj.codigo} - {obj.titulo}"
        elif modelo_lower in ['auditor', 'auditores']:
            obj = get_object_or_404(Auditor, pk=pk)
            titulo = f"Auditor: {obj.nombres} {obj.apellidos}"
        else:
            messages.error(request, f"Modelo '{modelo}' no válido para la generación de código QR.")
            return redirect('Aplicacion:dashboard')
    except Exception as e:
        messages.error(request, f"No se encontró el registro solicitado: {str(e)}")
        return redirect('Aplicacion:dashboard')

    data_uri = request.build_absolute_uri(request.path)

    try:
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=2,
        )
        qr.add_data(data_uri)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#1b2a47", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        qr_b64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    except Exception as e:
        qr_b64 = None

    return render(request, 'qr.html', {
        'obj': obj,
        'titulo': titulo,
        'modelo': modelo,
        'qr_b64': qr_b64,
        'data_uri': data_uri
    })

