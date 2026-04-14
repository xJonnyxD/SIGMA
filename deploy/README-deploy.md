# SIGMA v2 — Guía de Deploy en Ubuntu Server

## Requisitos del servidor

| Componente | Versión mínima | Instalación |
|---|---|---|
| Ubuntu Server | 22.04 LTS | — |
| Python | 3.11+ | `apt install python3.11 python3.11-venv` |
| PostgreSQL | 14+ | `apt install postgresql postgresql-contrib` |
| Redis | 7+ | `apt install redis-server` |
| Nginx | 1.18+ | `apt install nginx` |

---

## 1. Preparar el sistema

```bash
# Crear usuario dedicado
sudo useradd --system --shell /bin/bash --home /opt/sigma sigma
sudo mkdir -p /opt/sigma
sudo chown sigma:sigma /opt/sigma

# Crear directorios de logs y runtime
sudo mkdir -p /opt/sigma/logs /opt/sigma/staticfiles /opt/sigma/media
sudo chown -R sigma:sigma /opt/sigma
```

---

## 2. Clonar el repositorio

```bash
sudo -u sigma git clone https://github.com/xJonnyxD/SIGMA.git /opt/sigma
cd /opt/sigma
```

---

## 3. Entorno virtual y dependencias

```bash
sudo -u sigma python3.11 -m venv /opt/sigma/venv
sudo -u sigma /opt/sigma/venv/bin/pip install --upgrade pip
sudo -u sigma /opt/sigma/venv/bin/pip install -r requirements.txt
```

---

## 4. Base de datos PostgreSQL

```bash
sudo -u postgres psql -c "CREATE USER sigma_user WITH PASSWORD 'TU_PASSWORD_SEGURO';"
sudo -u postgres psql -c "CREATE DATABASE sigma_db OWNER sigma_user;"
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE sigma_db TO sigma_user;"

# Activar extensión para trigram similarity (FTS)
sudo -u postgres psql -d sigma_db -c "CREATE EXTENSION IF NOT EXISTS pg_trgm;"
```

---

## 5. Configurar variables de entorno

```bash
sudo -u sigma cp /opt/sigma/.env.example /opt/sigma/.env
sudo -u sigma nano /opt/sigma/.env
```

Valores clave a configurar en `.env`:
```
SECRET_KEY=<genera con: python -c "import secrets; print(secrets.token_urlsafe(50))">
DEBUG=False
DB_PASSWORD=TU_PASSWORD_SEGURO
ALLOWED_HOSTS=tu-ip-o-dominio
SIGMA_NOMBRE_ENTIDAD=Alcaldía Municipal de San Salvador
REDIS_URL=redis://127.0.0.1:6379/0
```

---

## 6. Migraciones y archivos estáticos

```bash
cd /opt/sigma
sudo -u sigma /opt/sigma/venv/bin/python manage.py migrate
sudo -u sigma /opt/sigma/venv/bin/python manage.py collectstatic --noinput
sudo -u sigma /opt/sigma/venv/bin/python manage.py crear_usuarios_demo  # opcional
```

---

## 7. Instalar servicios systemd

```bash
# Copiar archivos de servicio
sudo cp /opt/sigma/deploy/sigma-gunicorn.service    /etc/systemd/system/
sudo cp /opt/sigma/deploy/sigma-daphne.service      /etc/systemd/system/
sudo cp /opt/sigma/deploy/sigma-celery.service      /etc/systemd/system/
sudo cp /opt/sigma/deploy/sigma-celerybeat.service  /etc/systemd/system/

# Activar y arrancar
sudo systemctl daemon-reload
sudo systemctl enable --now sigma-gunicorn sigma-daphne sigma-celery sigma-celerybeat

# Verificar estado
sudo systemctl status sigma-gunicorn
```

---

## 8. Configurar Nginx

```bash
sudo cp /opt/sigma/deploy/nginx.conf /etc/nginx/sites-available/sigma
sudo ln -s /etc/nginx/sites-available/sigma /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

---

## 9. Configurar Celery Beat (tareas programadas)

Una vez que `sigma-celerybeat` esté corriendo, entra al panel Django Admin → **Periodic Tasks** y crea:

| Tarea | Horario | Descripción |
|---|---|---|
| `sigma.calcular_predicciones` | `0 2 * * *` (cron) | Semáforo de riesgo — cada noche 02:00 |
| `sigma.sincronizar_federadas` | `*/30 * * * *` (cron) | Sync federación — cada 30 min |
| `sigma.verificar_integridad`  | `0 3 * * 0`  (cron) | Auditoría — cada domingo 03:00 |

---

## 10. SSL con Let's Encrypt (opcional pero recomendado)

```bash
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d sigma.tudominio.com
sudo systemctl reload nginx
```

---

## Comandos útiles

```bash
# Ver logs en vivo
sudo journalctl -u sigma-gunicorn -f
sudo journalctl -u sigma-daphne -f
sudo journalctl -u sigma-celery -f

# Reiniciar servicios
sudo systemctl restart sigma-gunicorn sigma-daphne sigma-celery sigma-celerybeat

# Verificar integridad de auditoría manualmente
sudo -u sigma /opt/sigma/venv/bin/python manage.py verificar_integridad_auditoria

# Recalcular predicciones manualmente
sudo -u sigma /opt/sigma/venv/bin/python manage.py calcular_predicciones
```
