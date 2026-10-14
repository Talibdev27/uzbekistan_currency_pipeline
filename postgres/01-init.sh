#!/bin/sh
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<EOSQL
    CREATE USER warehouse WITH PASSWORD 'warehouse';
    CREATE DATABASE warehouse OWNER warehouse;
    GRANT ALL PRIVILEGES ON DATABASE warehouse TO warehouse;
EOSQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "warehouse" <<EOSQL
    GRANT ALL ON SCHEMA public TO warehouse;
    CREATE SCHEMA IF NOT EXISTS raw AUTHORIZATION warehouse;
    CREATE SCHEMA IF NOT EXISTS staging AUTHORIZATION warehouse;
    CREATE SCHEMA IF NOT EXISTS marts AUTHORIZATION warehouse;

    CREATE TABLE IF NOT EXISTS raw.cbu_fx_rates (
        cbu_id           INTEGER,
        currency_code    VARCHAR(10) NOT NULL,
        numeric_code     VARCHAR(10),
        currency_name_en TEXT,
        currency_name_uz TEXT,
        currency_name_ru TEXT,
        nominal          NUMERIC(18, 6) NOT NULL,
        rate_uzs         NUMERIC(18, 6) NOT NULL,
        diff             NUMERIC(18, 6),
        rate_date        DATE NOT NULL,
        source_payload   JSONB NOT NULL,
        loaded_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        CONSTRAINT pk_cbu_fx_rates PRIMARY KEY (rate_date, currency_code)
    );

    CREATE INDEX IF NOT EXISTS idx_cbu_fx_rates_loaded_at
        ON raw.cbu_fx_rates (loaded_at);

    ALTER TABLE raw.cbu_fx_rates OWNER TO warehouse;
EOSQL
