from django.db import models
from django.contrib.auth.models import User
import uuid

class Normativa(models.Model):
    titulo = models.CharField(max_length=300)
    descripcion = models.TextField(blank=True)
    codigo = models.CharField(max_length=50, unique=True)
    fecha_emision = models.DateField()
    fecha_vencimiento = models.DateField(null=True, blank=True)
    archivo = models.FileField(upload_to='normativas/', null=True, blank=True)
    activa = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Normativa'
        verbose_name_plural = 'Normativas'

    def __str__(self):
        return f"{self.codigo} - {self.titulo}"


class Auditor(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, null=True, blank=True)
    nombres = models.CharField(max_length=200)
    apellidos = models.CharField(max_length=200)
    email = models.EmailField()
    telefono = models.CharField(max_length=20, blank=True)
    especialidad = models.CharField(max_length=200, blank=True)
    certificaciones = models.TextField(blank=True)
    activo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Auditor'
        verbose_name_plural = 'Auditores'

    def __str__(self):
        return f"{self.nombres} {self.apellidos}"


class Auditoria(models.Model):
    TIPO_CHOICES = [
        ('interna', 'Interna'),
        ('externa', 'Externa'),
    ]
    ESTADO_CHOICES = [
        ('planificada', 'Planificada'),
        ('en_curso', 'En Curso'),
        ('finalizada', 'Finalizada'),
        ('cancelada', 'Cancelada'),
    ]
    codigo = models.CharField(max_length=50, unique=True)
    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES)
    titulo = models.CharField(max_length=300)
    alcance = models.TextField(blank=True)
    objetivo = models.TextField(blank=True)
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='planificada')
    norma = models.ForeignKey(Normativa, on_delete=models.SET_NULL, null=True, blank=True)
    auditor_lider = models.ForeignKey(Auditor, on_delete=models.SET_NULL, null=True, related_name='auditorias_lideradas')
    equipo_auditores = models.ManyToManyField(Auditor, blank=True, related_name='auditorias_equipo')
    year = models.IntegerField()
    trimestre = models.IntegerField(choices=[(1, 'Q1'), (2, 'Q2'), (3, 'Q3'), (4, 'Q4')], null=True, blank=True)
    auditados = models.ManyToManyField(User, blank=True, related_name='auditorias_asignadas')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Auditoría'
        verbose_name_plural = 'Auditorías'

    def __str__(self):
        return f"{self.codigo} - {self.titulo}"

    def save(self, *args, **kwargs):
        if not self.year:
            self.year = self.fecha_inicio.year
        if not self.trimestre and self.fecha_inicio:
            self.trimestre = (self.fecha_inicio.month - 1) // 3 + 1
        super().save(*args, **kwargs)


class Hallazgo(models.Model):
    TIPO_CHOICES = [
        ('no_conformidad', 'No Conformidad'),
        ('observacion', 'Observación'),
        ('oportunidad_mejora', 'Oportunidad de Mejora'),
    ]
    NIVEL_RIESGO_CHOICES = [
        ('critico', 'Crítico'),
        ('alto', 'Alto'),
        ('medio', 'Medio'),
        ('bajo', 'Bajo'),
    ]
    codigo = models.CharField(max_length=50, unique=True)
    auditoria = models.ForeignKey(Auditoria, on_delete=models.CASCADE, related_name='hallazgos')
    descripcion = models.TextField()
    tipo = models.CharField(max_length=30, choices=TIPO_CHOICES)
    requisito_incumplido = models.TextField(blank=True)
    nivel_riesgo = models.CharField(max_length=20, choices=NIVEL_RIESGO_CHOICES, default='medio')
    impacto = models.IntegerField(default=1, help_text='1-5')
    probabilidad = models.IntegerField(default=1, help_text='1-5')
    evidencia_objetiva = models.TextField(blank=True)
    fecha_identificacion = models.DateField(auto_now_add=True)
    auditado = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='hallazgos')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Hallazgo'
        verbose_name_plural = 'Hallazgos'

    def __str__(self):
        return f"{self.codigo} - {self.get_tipo_display()}"

    @property
    def nivel_riesgo_calculado(self):
        riesgo = self.impacto * self.probabilidad
        if riesgo >= 20:
            return 'critico'
        elif riesgo >= 12:
            return 'alto'
        elif riesgo >= 6:
            return 'medio'
        return 'bajo'

    def save(self, *args, **kwargs):
        if self._state.adding:
            self.nivel_riesgo = self.nivel_riesgo_calculado
        super().save(*args, **kwargs)


class PlanAccion(models.Model):
    ESTADO_CHOICES = [
        ('pendiente', 'Pendiente'),
        ('en_progreso', 'En Progreso'),
        ('completada', 'Completada'),
        ('atrasada', 'Atrasada'),
    ]
    codigo = models.CharField(max_length=50, unique=True)
    hallazgo = models.ForeignKey(Hallazgo, on_delete=models.CASCADE, related_name='planes_accion')
    descripcion = models.TextField()
    actividades = models.TextField(blank=True)
    responsable = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='planes_accion')
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    presupuesto = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='pendiente')
    porcentaje_avance = models.IntegerField(default=0)
    fecha_cierre = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Plan de Acción'
        verbose_name_plural = 'Planes de Acción'

    def __str__(self):
        return f"{self.codigo} - {self.descripcion[:50]}"


class Evidencia(models.Model):
    plan_accion = models.ForeignKey(PlanAccion, on_delete=models.CASCADE, null=True, blank=True, related_name='evidencias')
    hallazgo = models.ForeignKey(Hallazgo, on_delete=models.CASCADE, null=True, blank=True, related_name='evidencias')
    nombre = models.CharField(max_length=200)
    descripcion = models.TextField(blank=True)
    archivo = models.FileField(upload_to='evidencias/')
    fecha_subida = models.DateTimeField(auto_now_add=True)
    usuario_subio = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)

    class Meta:
        verbose_name = 'Evidencia'
        verbose_name_plural = 'Evidencias'

    def __str__(self):
        return self.nombre
