#!/bin/bash
set -euo pipefail
# Executado apenas na primeira criação do volume. Flyway cria as tabelas.
# Cada API usa um usuário próprio, sem os privilégios do administrador do banco.
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=1 \
  --set app_user="$APP_DB_USER" --set app_pass="$APP_DB_PASSWORD" \
  --set db_name="$POSTGRES_DB" --set monitor_pass="$MONITOR_DB_PASSWORD" <<'SQL'
CREATE USER :"app_user" WITH PASSWORD :'app_pass';
ALTER DATABASE :"db_name" OWNER TO :"app_user";
REVOKE CONNECT ON DATABASE :"db_name" FROM PUBLIC;
CREATE USER lab_monitor WITH PASSWORD :'monitor_pass';
GRANT pg_monitor TO lab_monitor;
GRANT CONNECT ON DATABASE :"db_name" TO lab_monitor;
SQL
