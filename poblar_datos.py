#!/usr/bin/env python3
import os
import sys
import django

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'GRC.settings')
django.setup()

from django.contrib.auth.models import User, Group, Permission
from django.core.files.base import ContentFile
from django.core.management import call_command
from Aplicacion.models import Normativa, Auditor, Auditoria, Hallazgo, PlanAccion, Evidencia
from datetime import date, datetime, timedelta

def populate():
    print("Iniciando población de datos para la Plataforma GRC...")

    # 1. Crear Grupos / Roles
    admin_group, _ = Group.objects.get_or_create(name='Administrador')
    auditor_group, _ = Group.objects.get_or_create(name='Auditor')
    resp_group, _ = Group.objects.get_or_create(name='Responsable')

    # 2. Crear Usuarios de Ejemplo
    admin_user, _ = User.objects.get_or_create(
        username='admin',
        defaults={'email': 'admin@grc.com', 'first_name': 'Admin', 'last_name': 'Sistema', 'is_staff': True, 'is_superuser': True}
    )
    admin_user.set_password('admin123')
    admin_user.save()
    admin_user.groups.add(admin_group)

    auditor_user, _ = User.objects.get_or_create(
        username='auditor',
        defaults={'email': 'auditor@grc.com', 'first_name': 'Roberto', 'last_name': 'Gómez', 'is_staff': False}
    )
    auditor_user.set_password('auditor123')
    auditor_user.save()
    auditor_user.groups.add(auditor_group)

    resp_user, _ = User.objects.get_or_create(
        username='responsable',
        defaults={'email': 'responsable@grc.com', 'first_name': 'Ana', 'last_name': 'Martínez', 'is_staff': False}
    )
    resp_user.set_password('resp123')
    resp_user.save()
    resp_user.groups.add(resp_group)

    # Usuarios adicionales para responsabilidades
    usuarios = [admin_user, auditor_user, resp_user]
    for i in range(4, 11):
        u, _ = User.objects.get_or_create(
            username=f'usuario{i}',
            defaults={'email': f'usuario{i}@grc.com', 'first_name': f'Usuario{i}', 'last_name': 'Prueba'}
        )
        u.set_password('user123')
        u.save()
        u.groups.add(resp_group if i % 2 == 0 else auditor_group)
        usuarios.append(u)

    print("✓ Roles y Usuarios de prueba creados (admin/admin123, auditor/auditor123, responsable/resp123).")

    # 3. Crear 10 Normativas
    normativas_data = [
        ('ISO-9001-2015', 'Sistema de Gestión de Calidad', date(2023, 1, 15), date(2026, 1, 15)),
        ('ISO-27001-2022', 'Sistema de Gestión de Seguridad de la Información', date(2023, 3, 1), date(2026, 3, 1)),
        ('ISO-14001-2015', 'Sistema de Gestión Ambiental', date(2022, 5, 10), date(2025, 5, 10)),
        ('ISO-45001-2018', 'Seguridad y Salud en el Trabajo', date(2023, 6, 20), date(2026, 6, 20)),
        ('ISO-31000-2018', 'Gestión de Riesgos - Directrices', date(2022, 2, 1), None),
        ('SOX-ACT-2002', 'Ley Sarbanes-Oxley de Control Financiero', date(2021, 1, 1), None),
        ('COBIT-2019', 'Gobierno y Gestión de TI Empresarial', date(2023, 4, 15), date(2027, 4, 15)),
        ('GDPR-COMPLIANCE', 'Reglamento General de Protección de Datos', date(2022, 8, 1), None),
        ('PCI-DSS-v4.0', 'Estándar de Seguridad de Datos para Tarjetas de Pago', date(2023, 9, 10), date(2026, 9, 10)),
        ('NIST-CSF-2.0', 'Marco de Ciberseguridad NIST', date(2024, 1, 1), date(2027, 1, 1)),
    ]

    normativas_objs = []
    for cod, tit, emi, ven in normativas_data:
        n, _ = Normativa.objects.get_or_create(
            codigo=cod,
            defaults={
                'titulo': tit,
                'descripcion': f'Especificación técnica y marco normativo internacional para {tit}.',
                'fecha_emision': emi,
                'fecha_vencimiento': ven,
                'activa': True
            }
        )
        normativas_objs.append(n)

    print(f"✓ {len(normativas_objs)} Normativas creadas.")

    # 4. Crear 10 Auditores
    auditores_data = [
        ('Carlos', 'Mendoza', 'carlos.mendoza@grc.com', 'Calidad e ISO 9001', auditor_user),
        ('María', 'González', 'maria.gonzalez@grc.com', 'Ciberseguridad e ISO 27001', None),
        ('Pedro', 'Ramírez', 'pedro.ramirez@grc.com', 'Seguridad y Salud Laboral', None),
        ('Laura', 'Fernández', 'laura.fernandez@grc.com', 'Gestión Ambiental y Sustentabilidad', None),
        ('Jorge', 'Sánchez', 'jorge.sanchez@grc.com', 'Auditoría Financiera y SOX', None),
        ('Sofia', 'López', 'sofia.lopez@grc.com', 'Gobierno de TI y COBIT', None),
        ('Diego', 'Torres', 'diego.torres@grc.com', 'Protección de Datos y Privacidad', None),
        ('Elena', 'Vargas', 'elena.vargas@grc.com', 'Gestión de Riesgos Corporativos', None),
        ('Andrés', 'Castro', 'andres.castro@grc.com', 'Seguridad Operacional', None),
        ('Beatriz', 'Morales', 'beatriz.morales@grc.com', 'Cumplimiento Regulatorio y PCI-DSS', None),
    ]

    auditores_objs = []
    for nom, ape, em, esp, usr in auditores_data:
        a, _ = Auditor.objects.get_or_create(
            email=em,
            defaults={
                'user': usr,
                'nombres': nom,
                'apellidos': ape,
                'telefono': '+593 99 123 4567',
                'especialidad': esp,
                'certificaciones': f'Certificación Líder Internacional en {esp}',
                'activo': True
            }
        )
        auditores_objs.append(a)

    print(f"✓ {len(auditores_objs)} Auditores creados.")

    # 5. Crear 10 Auditorías
    auditorias_objs = []
    for i in range(10):
        t = 'interna' if i % 2 == 0 else 'externa'
        est = ['planificada', 'en_curso', 'finalizada', 'planificada', 'en_curso'][i % 5]
        inicio = date(2025, 1, 10) + timedelta(days=35 * i)
        fin = inicio + timedelta(days=7)
        a, _ = Auditoria.objects.get_or_create(
            codigo=f'AUD-2025-{i+1:03d}',
            defaults={
                'titulo': f'Auditoría {t.capitalize()} de Cumplimiento {normativas_objs[i % len(normativas_objs)].codigo}',
                'tipo': t,
                'alcance': f'Evaluación integral de procesos, sedes y matriz de riesgos correspondiente a la norma {normativas_objs[i % len(normativas_objs)].codigo}.',
                'objetivo': 'Verificar la conformidad de los controles operativos y estratégicos.',
                'fecha_inicio': inicio,
                'fecha_fin': fin,
                'estado': est,
                'norma': normativas_objs[i % len(normativas_objs)],
                'auditor_lider': auditores_objs[i % len(auditores_objs)],
                'year': inicio.year,
                'trimestre': (inicio.month - 1) // 3 + 1
            }
        )
        auditorias_objs.append(a)

    print(f"✓ {len(auditorias_objs)} Auditorías creadas.")

    # 6. Crear 10 Hallazgos
    tipos_h = ['no_conformidad', 'observacion', 'oportunidad_mejora']
    hallazgos_objs = []
    matrices = [(5,4), (4,5), (3,3), (2,2), (5,5), (4,3), (2,4), (1,2), (3,5), (2,1)]
    for i in range(10):
        imp, prob = matrices[i]
        aud = auditorias_objs[i % len(auditorias_objs)]
        h, _ = Hallazgo.objects.get_or_create(
            codigo=f'HAL-{aud.codigo}-{i+1:02d}',
            defaults={
                'auditoria': aud,
                'descripcion': f'Inconsistencia detectada durante la evaluación de la auditoría {aud.codigo}. Falta de documentación respaldatoria en el procedimiento {i+1}.',
                'tipo': tipos_h[i % 3],
                'requisito_incumplido': f'Cláusula {i+4}.2 del estándar {aud.norma.codigo if aud.norma else "Interno"}',
                'impacto': imp,
                'probabilidad': prob,
                'evidencia_objetiva': f'Muestra aleatoria de 10 registros donde 3 no presentaron firma de aprobación.',
                'auditado': usuarios[i % len(usuarios)]
            }
        )
        hallazgos_objs.append(h)

    print(f"✓ {len(hallazgos_objs)} Hallazgos creados.")

    # 7. Crear 10 Planes de Acción
    estados_p = ['pendiente', 'en_progreso', 'completada', 'atrasada']
    planes_objs = []
    for i in range(10):
        h = hallazgos_objs[i % len(hallazgos_objs)]
        inicio = date(2025, 3, 1) + timedelta(days=15 * i)
        fin = inicio + timedelta(days=30)
        est = estados_p[i % 4]
        avance = 100 if est == 'completada' else (50 if est == 'en_progreso' else (15 if est == 'atrasada' else 0))
        
        p, _ = PlanAccion.objects.get_or_create(
            codigo=f'PA-{h.codigo}',
            defaults={
                'hallazgo': h,
                'descripcion': f'Plan de acción correctiva y mitigación de causa raíz para el hallazgo {h.codigo}.',
                'actividades': '1. Análisis causa raíz (5 Por qués)\n2. Modificación de procedimiento operativo\n3. Capacitación al personal\n4. Auditoría de verificación',
                'responsable': usuarios[i % len(usuarios)],
                'fecha_inicio': inicio,
                'fecha_fin': fin,
                'presupuesto': 1200.00 + (i * 350.00),
                'estado': est,
                'porcentaje_avance': avance,
                'fecha_cierre': fin if est == 'completada' else None
            }
        )
        planes_objs.append(p)

    print(f"✓ {len(planes_objs)} Planes de Acción creados.")

    # 8. Crear 10 Evidencias
    evidencias_objs = []
    for i in range(10):
        p = planes_objs[i % len(planes_objs)]
        h = hallazgos_objs[i % len(hallazgos_objs)]
        e, created = Evidencia.objects.get_or_create(
            nombre=f'Evidencia_Respaldatoria_{i+1}.pdf',
            defaults={
                'plan_accion': p,
                'hallazgo': h,
                'descripcion': f'Documento firmado y escaneado de verificación para el plan {p.codigo}.',
                'usuario_subio': usuarios[i % len(usuarios)]
            }
        )
        if created or not e.archivo:
            dummy_content = f"Evidencia digital oficial GRC Nro {i+1}\nHallazgo: {h.codigo}\nPlan: {p.codigo}\nFecha: {date.today()}".encode('utf-8')
            e.archivo.save(f'evidencia_{i+1}.txt', ContentFile(dummy_content), save=True)
            
        evidencias_objs.append(e)

    print(f"✓ {len(evidencias_objs)} Evidencias creadas con archivos adjuntos.")

    # Exportar fixture JSON
    try:
        os.makedirs(os.path.join('Aplicacion', 'fixtures'), exist_ok=True)
        fixture_path = os.path.join('Aplicacion', 'fixtures', 'initial_data.json')
        with open(fixture_path, 'w', encoding='utf-8') as f:
            call_command('dumpdata', 'Aplicacion', 'auth.Group', indent=2, stdout=f)
        print(f"✓ Fixture generado exitosamente en {fixture_path}")
    except Exception as ex:
        print(f"Aviso al generar fixture: {ex}")

    print("\n========================================================")
    print("¡Población de datos completada exitosamente!")
    print("Credenciales de acceso creadas:")
    print("  1. Administrador -> Usuario: admin | Clave: admin123")
    print("  2. Auditor       -> Usuario: auditor | Clave: auditor123")
    print("  3. Responsable   -> Usuario: responsable | Clave: resp123")
    print("========================================================\n")

if __name__ == '__main__':
    populate()
