#!/usr/bin/env python3
"""Genera los instaladores de GRC Audit: APK Android, EXE Windows y RPM Fedora.

Uso:
    python3 build_installers.py [--url https://grc-m4z2.onrender.com/]

Variables de entorno (opcionales):
    ANDROID_SDK   -> ruta al Android SDK (default /tmp/opencode/android-sdk)
    JDK_HOME      -> ruta al JDK (default /tmp/opencode/jdk17)
    ZIG_BIN       -> ruta al binario de zig (default /tmp/opencode/zig/zig)
"""
import argparse
import hashlib
import io
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time

# ────────────────────────────────────────────────────────────
# Rutas y configuración
# ────────────────────────────────────────────────────────────
PROYECTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALADORES = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(PROYECTO, 'media', 'descargas')
ICON = os.path.join(PROYECTO, 'static', 'img', 'icons', 'icon-512.png')

ANDROID_SDK = os.environ.get('ANDROID_SDK', '/tmp/opencode/android-sdk')
JDK = os.environ.get('JDK_HOME', '/tmp/opencode/jdk17')
ZIG = os.environ.get('ZIG_BIN', '/tmp/opencode/zig/zig')

BT = os.path.join(ANDROID_SDK, 'build-tools', '34.0.0')
ANDROID_JAR = os.path.join(ANDROID_SDK, 'platforms', 'android-34', 'android.jar')

APK_OUT = os.path.join(OUT_DIR, 'GRC-Audit-Android.apk')
EXE_OUT = os.path.join(OUT_DIR, 'GRC-Audit-Windows.exe')
RPM_OUT = os.path.join(OUT_DIR, 'GRC-Audit-Fedora.rpm')

KS_PASS = 'grcaudit123'
KS_PATH = os.path.join(INSTALADORES, 'release.keystore')
PACKAGE = 'com.grcaudit.app'

# ────────────────────────────────────────────────────────────
# Android APK
# ────────────────────────────────────────────────────────────
def run(cmd, desc=None):
    print('  ->', desc or ' '.join(cmd))
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def build_apk(url):
    src_dir = os.path.join(INSTALADORES, 'android')
    manifest = os.path.join(src_dir, 'AndroidManifest.xml')
    main_java = os.path.join(src_dir, 'src', PACKAGE.replace('.', '/'), 'MainActivity.java')

    # URL incrustada en MainActivity.java
    with open(main_java, 'r', encoding='utf-8') as f:
        java = f.read()
    import re
    java = re.sub(r'APP_URL = ".*"', 'APP_URL = "%s"' % url, java, count=1)
    with open(main_java, 'w', encoding='utf-8') as f:
        f.write(java)

    work = tempfile.mkdtemp(prefix='grc-apk-')
    try:
        compiled = os.path.join(work, 'compiled_res.zip')
        base = os.path.join(work, 'base.apk')
        gen = os.path.join(work, 'gen')
        classes = os.path.join(work, 'classes')
        dex_dir = os.path.join(work, 'dex')
        withdex = os.path.join(work, 'withdex.apk')
        aligned = os.path.join(work, 'aligned.apk')
        os.makedirs(gen), os.makedirs(classes), os.makedirs(dex_dir)

        run([os.path.join(BT, 'aapt2'), 'compile', '--dir', os.path.join(src_dir, 'res'),
             '-o', compiled], 'aapt2 compile')
        run([os.path.join(BT, 'aapt2'), 'link', '-o', base,
             '-I', ANDROID_JAR, '--manifest', manifest, '-R', compiled,
             '--auto-add-overlay', '--java', gen], 'aapt2 link')
        run([os.path.join(JDK, 'bin', 'javac'), '-source', '1.8', '-target', '1.8',
             '-bootclasspath', ANDROID_JAR, '-d', classes, main_java,
             os.path.join(gen, PACKAGE.replace('.', '/'), 'R.java')], 'javac')
        r_classes = [os.path.join(classes, PACKAGE.replace('.', '/'), f)
                     for f in ['MainActivity.class', 'MainActivity$1.class',
                               'R.class', 'R$string.class', 'R$mipmap.class']]
        run([os.path.join(BT, 'd8'), '--release', '--lib', ANDROID_JAR,
             '--output', dex_dir] + r_classes, 'd8')
        shutil.copy(base, withdex)
        run(['zip', '-q', '-j', withdex, os.path.join(dex_dir, 'classes.dex')], 'dex -> apk')
        run([os.path.join(BT, 'zipalign'), '-f', '4', withdex, aligned], 'zipalign')
        run([os.path.join(BT, 'apksigner'), 'sign',
             '--ks', KS_PATH, '--ks-key-alias', 'grcaudit',
             '--ks-pass', 'pass:%s' % KS_PASS, '--key-pass', 'pass:%s' % KS_PASS,
             '--v4-signing-enabled', 'false',
             '--out', APK_OUT, aligned], 'apksigner sign')
        print('  APK generado:', APK_OUT, os.path.getsize(APK_OUT), 'bytes')
    finally:
        shutil.rmtree(work, ignore_errors=True)

# ────────────────────────────────────────────────────────────
# Windows EXE
# ────────────────────────────────────────────────────────────
LAUNCHER_WIN = r"""
#include <windows.h>
#include <shellapi.h>

static const wchar_t* APP_URL = L"__URL__";

static int launch(LPCWSTR app, LPCWSTR arg) {
    HINSTANCE r = ShellExecuteW(NULL, L"open", app, arg, NULL, SW_SHOW);
    return ((INT_PTR)r > 32) ? 0 : -1;
}

int WINAPI WinMain(HINSTANCE hInstance, HINSTANCE hPrevInstance,
                   PSTR lpCmdLine, int nCmdShow) {
    (void)hInstance; (void)hPrevInstance; (void)lpCmdLine; (void)nCmdShow;
    wchar_t appArg[4096];
    wsprintfW(appArg, L"--app=%s", APP_URL);

    if (launch(L"msedge", appArg) == 0) return 0;
    if (launch(L"chrome", appArg) == 0) return 0;
    if (launch(L"chromium", appArg) == 0) return 0;

    HINSTANCE r = ShellExecuteW(NULL, L"open", APP_URL, NULL, NULL, SW_SHOW);
    if ((INT_PTR)r > 32) return 0;

    MessageBoxW(NULL, L"No se pudo abrir la Plataforma GRC.\n"
                      L"Comprueba tu conexion o instala Chrome/Edge.",
                L"GRC Audit", MB_OK | MB_ICONERROR);
    return 1;
}
"""

def build_exe(url):
    src = LAUNCHER_WIN.replace('__URL__', url)
    work = tempfile.mkdtemp(prefix='grc-exe-')
    try:
        cfile = os.path.join(work, 'launcher.c')
        with open(cfile, 'w') as f:
            f.write(src)
        emit = os.path.join(work, 'GRC-Audit-Windows')
        run([ZIG, 'build-exe', cfile, '-target', 'x86_64-windows-gnu',
             '-O', 'ReleaseFast', '-femit-bin=' + emit, '-lc', '-luser32',
             '-lshell32', '--subsystem', 'windows'], 'zig -> Windows EXE')
        shutil.copy(emit, EXE_OUT)
        print('  EXE generado:', EXE_OUT, os.path.getsize(EXE_OUT), 'bytes')
    finally:
        shutil.rmtree(work, ignore_errors=True)

# ────────────────────────────────────────────────────────────
# RPM Fedora (generador puro Python)
# ────────────────────────────────────────────────────────────
NULL, INT16, INT32, INT64 = 0, 3, 4, 5
STRING, BIN, STRING_ARRAY, I18NSTRING = 6, 7, 8, 9

RPMTAG_NAME, RPMTAG_VERSION, RPMTAG_RELEASE = 1000, 1001, 1002
RPMTAG_EPOCH, RPMTAG_SUMMARY, RPMTAG_DESCRIPTION = 1003, 1004, 1005
RPMTAG_BUILDTIME, RPMTAG_BUILDHOST = 1006, 1007
RPMTAG_SIZE, RPMTAG_LICENSE, RPMTAG_GROUP = 1009, 1014, 1016
RPMTAG_OS, RPMTAG_ARCH = 1021, 1022
RPMTAG_FILESIZES, RPMTAG_FILEMODES = 1028, 1030
RPMTAG_FILERDEVS, RPMTAG_FILEMTIMES = 1033, 1034
RPMTAG_FILEDIGESTS, RPMTAG_FILELINKTOS, RPMTAG_FILEFLAGS = 1035, 1036, 1037
RPMTAG_FILEUSERNAME, RPMTAG_FILEGROUPNAME, RPMTAG_SOURCERPM = 1039, 1040, 1044
RPMTAG_ARCHIVESIZE, RPMTAG_PROVIDENAME = 1046, 1047
RPMTAG_PROVIDEFLAGS, RPMTAG_PROVIDEVERSION = 1112, 1113
RPMTAG_REQUIREFLAGS, RPMTAG_REQUIRENAME, RPMTAG_REQUIREVERSION = 1048, 1049, 1050
RPMTAG_RPMVERSION, RPMTAG_FILEDEVICES, RPMTAG_FILEINODES = 1064, 1095, 1096
RPMTAG_FILELANGS, RPMTAG_DIRINDEXES, RPMTAG_BASENAMES, RPMTAG_DIRNAMES = 1097, 1116, 1117, 1118
RPMTAG_PAYLOADFORMAT, RPMTAG_PAYLOADCOMPRESSOR, RPMTAG_PAYLOADFLAGS = 1124, 1125, 1126
RPMTAG_PLATFORM = 1132
RPMTAG_FILEDIGESTALGO = 5011
RPMTAG_PAYLOADDIGEST, RPMTAG_PAYLOADDIGESTALGO = 5092, 5093
RPMTAG_PAYLOADDIGESTALT = 5097
RPMTAG_HEADERI18NTABLE = 100

RPMSENSE_RPMLIB = 0x1000000
RPMSENSE_LESS = 0x2
RPMSENSE_EQUAL = 0x8

TYPE_ALIGN = {INT16: 2, INT32: 4, INT64: 8}

NAME = 'grc-audit'
VERSION = '2.0'
RELEASE = '1.fc43'
PLATFORM = 'noarch-redhat-linux-gnu'
ARCH = 'noarch'
OS = 'linux'


def align_up(v, a):
    return (v + a - 1) & ~(a - 1)


def build_header(entries_list, region_tag=None):
    entries = sorted(entries_list, key=lambda e: e[0])
    out = []
    data = b''
    for tag, typ, count, raw in entries:
        a = TYPE_ALIGN.get(typ, 1)
        while len(data) % a != 0:
            data += b'\0'
        out.append((tag, typ, len(data), count))
        data += raw
    if region_tag is not None:
        trailer_offset = len(data)
        il_total = len(entries) + 1
        trailer_blob = struct.pack('>IIiI', region_tag, 7, -(il_total * 16), 16)
        data += trailer_blob
        out = [(region_tag, 7, trailer_offset, 16)] + out
    blob = struct.pack('>4sBBHII', b'\x8e\xad\xe8\x01', 0, 0, 0, len(out), len(data))
    for tag, typ, offset, count in out:
        blob += struct.pack('>IIII', tag, typ, offset, count)
    blob += data
    return blob


def i32(v):
    return struct.pack('>i', v)


def i32a(vals):
    return b''.join(struct.pack('>i', v) for v in vals)


def i16a(vals):
    return b''.join(struct.pack('>H', v) for v in vals)


def s(v):
    return v.encode('utf-8') + b'\0'


def sa(vals):
    return b''.join(v.encode('utf-8') + b'\0' for v in vals)


def cpin(v):
    return struct.pack('>q', v)


def make_launcher_script(url):
    return """#!/bin/sh
# Lanzador de la Plataforma GRC Audit
# Abre la app en una ventana de aplicacion independiente (sin pestanas ni barra de direcciones)
GRC_URL="%s"
for b in google-chrome google-chrome-stable chromium chromium-browser microsoft-edge microsoft-edge-stable; do
    if command -v "$b" >/dev/null 2>&1; then
        nohup "$b" --app="$GRC_URL" --window-size=1366,800 >/dev/null 2>&1 &
        exit 0
    fi
done
if command -v xdg-open >/dev/null 2>&1; then
    nohup xdg-open "$GRC_URL" >/dev/null 2>&1 &
    exit 0
fi
echo "No se encontro un navegador compatible."
exit 1
""" % url


def build_rpm(url):
    launcher = make_launcher_script(url)
    desktop = """[Desktop Entry]
Type=Application
Version=2.0
Name=GRC Audit
GenericName=Plataforma GRC
Comment=Plataforma de Auditoria y Cumplimiento Normativo
Exec=/usr/bin/grc-audit
Icon=grc-audit
Terminal=false
Categories=Office;Finance;ProjectManagement;
StartupNotify=true
"""
    with open(ICON, 'rb') as f:
        icon_data = f.read()

    ahora = int(time.time())
    directorios = [
        ('/usr/bin/', 0o40755, 0, [('grc-audit', launcher.encode('utf-8'), 0o100755)]),
        ('/usr/share/applications/', 0o40755, 0, [('grc-audit.desktop', desktop.encode('utf-8'), 0o100644)]),
        ('/usr/share/icons/hicolor/512x512/apps/', 0o40755, 0, [('grc-audit.png', icon_data, 0o100644)]),
    ]

    basenames, dirnames, dirindexes = [], [], []
    filesizes, filemodes, filermtimes = [], [], []
    filedigests, filelinktos, fileflags = [], [], []
    fileusers, filegroups, filedevices = [], [], []
    fileinodes, filelangs = [], []

    ino = 100
    total_size = 0
    for dpath, dmode, _, files in directorios:
        dirnames.append(dpath)
        d_idx = len(dirnames) - 1
        for fname, fdata, fmode in files:
            basenames.append(fname)
            dirindexes.append(d_idx)
            filesizes.append(len(fdata))
            total_size += len(fdata)
            filemodes.append(fmode)
            filermtimes.append(ahora)
            filedigests.append(hashlib.sha256(fdata).hexdigest())
            filelinktos.append('')
            fileflags.append(0)
            fileusers.append('root')
            filegroups.append('root')
            filedevices.append(0)
            fileinodes.append(ino)
            ino += 1
            filelangs.append('')

    def cpio_entry(name, mode, inode, data):
        fsize = len(data)
        nlink = 1
        hdr = b'070701' + struct.pack('>8s8s8s8s8s8s8s8s8s8s8s8s8s',
                          b'%08x' % inode, b'%08x' % mode,
                          b'%08x' % 0, b'%08x' % 0, b'%08x' % nlink,
                          b'%08x' % ahora, b'%08x' % fsize,
                          b'%08x' % 0, b'%08x' % 0, b'%08x' % 0,
                          b'%08x' % 0, b'%08x' % (len(name) + 1),
                          b'%08x' % 0)
        entry = hdr + name.encode('utf-8') + b'\0'
        while len(entry) % 4 != 0:
            entry += b'\0'
        entry += data
        while len(entry) % 4 != 0:
            entry += b'\0'
        return entry

    payload = io.BytesIO()
    ino = 1
    for dpath, dmode, _, files in directorios:
        for fname, fdata, fmode in files:
            payload.write(cpio_entry('./' + dpath.lstrip('/') + fname, fmode, ino, fdata))
            ino += 1
    payload.write(cpio_entry('TRAILER!!!', 0, 0, b''))
    payload_bytes = payload.getvalue()
    archivesize = len(payload_bytes)
    payload_gz = __import__('gzip').compress(payload_bytes, 9)

    reqs = [
        ('rpmlib(CompressedFileNames)', '3.0.4-1'),
        ('rpmlib(FileDigests)', '4.6.0-1'),
        ('rpmlib(PayloadFilesHavePrefix)', '4.0-1'),
    ]
    req_flags = [RPMSENSE_RPMLIB | RPMSENSE_LESS | RPMSENSE_EQUAL] * len(reqs)

    main_entries = [
        (RPMTAG_HEADERI18NTABLE, STRING_ARRAY, 1, sa(['C'])),
        (RPMTAG_NAME, STRING, 1, s(NAME)),
        (RPMTAG_VERSION, STRING, 1, s(VERSION)),
        (RPMTAG_RELEASE, STRING, 1, s(RELEASE)),
        (RPMTAG_EPOCH, INT32, 1, i32(0)),
        (RPMTAG_SUMMARY, I18NSTRING, 1, s('Plataforma GRC de Auditoria y Cumplimiento Normativo')),
        (RPMTAG_DESCRIPTION, I18NSTRING, 1, s('Lanzador de escritorio para la Plataforma GRC Audit. Abre la aplicacion web de gestion de auditorias, riesgos y cumplimiento normativo.')),
        (RPMTAG_BUILDTIME, INT32, 1, i32(ahora)),
        (RPMTAG_BUILDHOST, STRING, 1, s('grc-audit')),
        (RPMTAG_SIZE, INT32, 1, i32(total_size)),
        (RPMTAG_LICENSE, STRING, 1, s('MIT')),
        (RPMTAG_GROUP, I18NSTRING, 1, s('Productivity/Office')),
        (RPMTAG_OS, STRING, 1, s(OS)),
        (RPMTAG_ARCH, STRING, 1, s(ARCH)),
        (RPMTAG_SOURCERPM, STRING, 1, s('%s-%s-%s.src.rpm' % (NAME, VERSION, RELEASE))),
        (RPMTAG_RPMVERSION, STRING, 1, s('6.0.2')),
        (RPMTAG_PLATFORM, STRING, 1, s(PLATFORM)),
        (RPMTAG_PAYLOADFORMAT, STRING, 1, s('cpio')),
        (RPMTAG_PAYLOADCOMPRESSOR, STRING, 1, s('gzip')),
        (RPMTAG_PAYLOADFLAGS, STRING, 1, s('9')),
        (RPMTAG_FILESIZES, INT32, len(filesizes), i32a(filesizes)),
        (RPMTAG_FILEMODES, INT16, len(filemodes), i16a(filemodes)),
        (RPMTAG_FILERDEVS, INT16, len(filemodes), i16a([0] * len(filemodes))),
        (RPMTAG_FILEMTIMES, INT32, len(filermtimes), i32a(filermtimes)),
        (RPMTAG_FILEDIGESTS, STRING_ARRAY, len(filedigests), sa(filedigests)),
        (RPMTAG_FILEDIGESTALGO, INT32, 1, i32(8)),
        (RPMTAG_FILELINKTOS, STRING_ARRAY, len(filelinktos), sa(filelinktos)),
        (RPMTAG_FILEFLAGS, INT32, len(fileflags), i32a(fileflags)),
        (RPMTAG_FILEUSERNAME, STRING_ARRAY, len(fileusers), sa(fileusers)),
        (RPMTAG_FILEGROUPNAME, STRING_ARRAY, len(filegroups), sa(filegroups)),
        (RPMTAG_FILEDEVICES, INT32, len(filedevices), i32a(filedevices)),
        (RPMTAG_FILEINODES, INT32, len(fileinodes), i32a(fileinodes)),
        (RPMTAG_FILELANGS, STRING_ARRAY, len(filelangs), sa(filelangs)),
        (RPMTAG_DIRINDEXES, INT32, len(dirindexes), i32a(dirindexes)),
        (RPMTAG_BASENAMES, STRING_ARRAY, len(basenames), sa(basenames)),
        (RPMTAG_DIRNAMES, STRING_ARRAY, len(dirnames), sa(dirnames)),
        (RPMTAG_ARCHIVESIZE, INT32, 1, i32(archivesize)),
        (RPMTAG_PROVIDENAME, STRING_ARRAY, 1, sa([NAME])),
        (RPMTAG_PROVIDEFLAGS, INT32, 1, i32a([0])),
        (RPMTAG_PROVIDEVERSION, STRING_ARRAY, 1, sa([VERSION + '-' + RELEASE])),
        (RPMTAG_REQUIRENAME, STRING_ARRAY, len(reqs), sa([r[0] for r in reqs])),
        (RPMTAG_REQUIREFLAGS, INT32, len(reqs), i32a(req_flags)),
        (RPMTAG_REQUIREVERSION, STRING_ARRAY, len(reqs), sa([r[1] for r in reqs])),
        (RPMTAG_PAYLOADDIGEST, STRING_ARRAY, 1, sa([hashlib.sha256(payload_gz).hexdigest()])),
        (RPMTAG_PAYLOADDIGESTALGO, INT32, 1, i32(8)),
        (RPMTAG_PAYLOADDIGESTALT, STRING_ARRAY, 1, sa([hashlib.sha256(payload_bytes).hexdigest()])),
    ]
    main_blob = build_header(main_entries, region_tag=63)

    sha256_hex = hashlib.sha256(main_blob).hexdigest()
    sig_entries = [
        (273, STRING, 1, s(sha256_hex)),
        (1000, INT32, 1, i32(len(main_blob) + len(payload_gz))),
    ]
    sig_blob = build_header(sig_entries, region_tag=62)

    lead = struct.pack('>4sBBhh66shh16s', b'\xed\xab\xee\xdb', 3, 0, 0, 1,
                       NAME.encode()[:66], 1, 5, b'\0' * 16)
    assert len(lead) == 96, len(lead)

    rpm_bytes = lead + sig_blob + main_blob + payload_gz
    with open(RPM_OUT, 'wb') as f:
        f.write(rpm_bytes)
    print('  RPM generado:', RPM_OUT, os.path.getsize(RPM_OUT), 'bytes')


# ────────────────────────────────────────────────────────────
# Main
# ────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', default=os.environ.get('GRC_URL', 'https://grc-m4z2.onrender.com/'))
    args = ap.parse_args()
    url = args.url.rstrip('/') + '/'

    os.makedirs(OUT_DIR, exist_ok=True)

    if not os.path.exists(KS_PATH):
        print('[*] Generando keystore de firma...')
        subprocess.run([os.path.join(JDK, 'bin', 'keytool'), '-genkeypair', '-v',
                        '-keystore', KS_PATH, '-alias', 'grcaudit', '-keyalg', 'RSA',
                        '-keysize', '2048', '-validity', '10000',
                        '-storepass', KS_PASS, '-keypass', KS_PASS,
                        '-dname', 'CN=GRC Audit, OU=GRC, O=GRC, L=Quito, ST=Pichincha, C=EC'],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    print('[*] URL incrustada:', url)
    print('[*] APK Android')
    build_apk(url)
    print('[*] EXE Windows')
    build_exe(url)
    print('[*] RPM Fedora')
    build_rpm(url)
    print('[*] Instaladores listos en', OUT_DIR)


if __name__ == '__main__':
    main()
