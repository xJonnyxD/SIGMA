# -*- coding: utf-8 -*-
"""
SIGMA - Backup completo en ZIP
Uso: python hacer_backup.py
"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
import zipfile
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from decouple import config as env_config

PROYECTO = Path(r"D:\sigma_alcaldia")
TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M")
ZIP_NOMBRE = f"SIGMA_BACKUP_{TIMESTAMP}.zip"
ZIP_DESTINO = PROYECTO / ZIP_NOMBRE

# Carpetas/archivos a EXCLUIR del ZIP
EXCLUIR = {
    "venv", "__pycache__", "logs",
    "cloudflare_log.txt", "cloudflare_url.txt",
    ".git",
}
EXCLUIR_EXT = {".pyc", ".pyo", ".log"}

# ── Buscar pg_dump ──────────────────────────────────────────
def encontrar_pg_dump():
    for version in ["18", "17", "16", "15", "14", "13"]:
        ruta = Path(rf"C:\Program Files\PostgreSQL\{version}\bin\pg_dump.exe")
        if ruta.exists():
            return str(ruta)
    # Intentar desde PATH
    try:
        subprocess.run(["pg_dump", "--version"], capture_output=True, check=True)
        return "pg_dump"
    except Exception:
        return None

# ── Dump de la BD ───────────────────────────────────────────
def hacer_dump_bd():
    pg_dump = encontrar_pg_dump()
    if not pg_dump:
        print("  ⚠ pg_dump no encontrado. Saltando backup de BD.")
        print("    Agrega C:\\Program Files\\PostgreSQL\\XX\\bin al PATH.")
        return None

    sql_path = PROYECTO / "sigma_db_backup.sql"
    env = os.environ.copy()
    env["PGPASSWORD"] = env_config('DB_PASSWORD')

    db_host = env_config('DB_HOST', default='localhost')
    db_port = env_config('DB_PORT', default='5432')
    db_user = env_config('DB_USER', default='postgres')
    db_name = env_config('DB_NAME', default='sigma_db')

    print(f"  Usando: {pg_dump}")
    result = subprocess.run(
        [pg_dump, "-h", db_host, "-p", db_port,
         "-U", db_user, "-d", db_name,
         "-f", str(sql_path), "--no-password"],
        env=env, capture_output=True, text=True
    )

    if result.returncode != 0:
        print(f"  ✗ Error en pg_dump: {result.stderr.strip()}")
        return None

    size = sql_path.stat().st_size / 1024
    print(f"  ✓ sigma_db_backup.sql ({size:.1f} KB)")
    return sql_path

# ── Crear ZIP ───────────────────────────────────────────────
def crear_zip(sql_path):
    total = 0
    print(f"\n[3/4] Creando ZIP: {ZIP_NOMBRE}")

    with zipfile.ZipFile(ZIP_DESTINO, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:

        # Agregar dump de BD si existe
        if sql_path and sql_path.exists():
            zf.write(sql_path, "sigma_db_backup.sql")
            total += 1

        # Recorrer el proyecto
        for ruta in PROYECTO.rglob("*"):
            # Saltar el propio ZIP
            if ruta == ZIP_DESTINO:
                continue
            # Saltar el SQL temporal
            if sql_path and ruta == sql_path:
                continue

            # Verificar exclusiones
            partes = ruta.parts
            excluir = False
            for parte in partes:
                if parte in EXCLUIR:
                    excluir = True
                    break
                if parte.startswith("SIGMA_BACKUP_"):
                    excluir = True
                    break
            if excluir:
                continue
            if ruta.suffix in EXCLUIR_EXT:
                continue
            if not ruta.is_file():
                continue

            # Ruta dentro del ZIP
            arcname = "sigma_alcaldia/" + str(ruta.relative_to(PROYECTO))
            zf.write(ruta, arcname)
            total += 1

            if total % 50 == 0:
                print(f"    ... {total} archivos", end="\r")

    return total

# ── Generar RESTAURAR.md ────────────────────────────────────
def generar_restaurar_md(sql_incluido):
    contenido = f"""# SIGMA - Guía de Restauración

Backup generado: {datetime.now().strftime("%d/%m/%Y %H:%M")}

---

## Requisitos previos

1. **Python 3.13** — https://www.python.org/downloads/
   _(marcar "Add Python to PATH")_

2. **PostgreSQL 15+** — https://www.postgresql.org/download/windows/
   _(usuario y contraseña según tu `.env`)_

3. **Docker Desktop** — https://www.docker.com/products/docker-desktop/
   _(para OnlyOffice)_

4. **cloudflared** (acceso remoto):
   ```
   winget install Cloudflare.cloudflared
   ```

---

## Pasos de restauración

### 1. Extraer el ZIP
Extrae `{ZIP_NOMBRE}` en `D:\\` para obtener `D:\\sigma_alcaldia\\`

### 2. Crear entorno virtual
```bat
cd D:\\sigma_alcaldia
python -m venv venv
venv\\Scripts\\activate
pip install -r requirements.txt
```

### 3. Crear y restaurar la base de datos
```bat
# En cmd como administrador:
psql -U postgres -c "CREATE DATABASE sigma_db;"
psql -U postgres -d sigma_db -f sigma_db_backup.sql
```
{"_(El archivo sigma_db_backup.sql está incluido en el ZIP)_" if sql_incluido else "_(No se incluyó dump de BD — restaurar manualmente)_"}

### 4. Verificar .env
El archivo `.env` ya está incluido. Abrirlo y confirmar las credenciales.

### 5. Aplicar migraciones
```bat
cd D:\\sigma_alcaldia
venv\\Scripts\\activate
python manage.py migrate
```

### 6. Iniciar el sistema
```bat
# Doble clic en:
INICIAR_SIGMA.bat
```

---

## Credenciales
- **BD:** ver credenciales en `.env`
- **OnlyOffice JWT:** sigma_onlyoffice_2026
- **Admins:** en la BD restaurada

---

## Contenido del ZIP
```
{ZIP_NOMBRE}
├── sigma_db_backup.sql      ← Dump PostgreSQL
└── sigma_alcaldia/
    ├── .env                 ← Variables de entorno (SECRETO)
    ├── requirements.txt     ← Dependencias Python
    ├── manage.py
    ├── config/
    ├── core/
    ├── media/               ← Archivos subidos por usuarios
    ├── INICIAR_SIGMA.bat
    ├── SIGMA_DJANGO.bat
    └── SIGMA_CLOUDFLARE.bat
```
"""
    return contenido

# ── Main ────────────────────────────────────────────────────
def main():
    print()
    print("=" * 52)
    print("  SIGMA - BACKUP COMPLETO (ZIP)")
    print("=" * 52)
    print()

    # 1. Dump BD
    print("[1/4] Backup de base de datos (PostgreSQL)...")
    sql_path = hacer_dump_bd()
    print()

    # 2. Generar RESTAURAR.md temporal
    print("[2/4] Generando guía de restauración...")
    restaurar_path = PROYECTO / "RESTAURAR.md"
    restaurar_path.write_text(generar_restaurar_md(sql_path is not None), encoding="utf-8")
    print("  ✓ RESTAURAR.md generado")
    print()

    # 3. Crear ZIP
    total = crear_zip(sql_path)

    # 4. Limpiar temporales
    if sql_path and sql_path.exists():
        sql_path.unlink()

    # 5. Resumen
    size_mb = ZIP_DESTINO.stat().st_size / (1024 * 1024)
    print(f"\n[4/4] Verificando...")
    print()
    print("═" * 52)
    print("  BACKUP COMPLETADO")
    print("═" * 52)
    print(f"  Archivo:  {ZIP_NOMBRE}")
    print(f"  Tamaño:   {size_mb:.1f} MB")
    print(f"  Archivos: {total}")
    print(f"  BD:       {'✓ incluida' if sql_path else '✗ no incluida (ver RESTAURAR.md)'}")
    print()
    print("  SIGUIENTE PASO:")
    print(f"  Copia '{ZIP_NOMBRE}' a tu USB")
    print("═" * 52)
    print()

    # Abrir carpeta en explorador
    os.startfile(str(PROYECTO))

if __name__ == "__main__":
    main()
