#!/bin/bash
set -e

SEED_FILE="/app/seeds/submission_searcher.jsonl"

# ── 1. Aguarda o banco estar pronto ──────────────────────────────────────────
echo "[startup] Aguardando banco de dados..."
until python -c "
import os, asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

async def ping():
    engine = create_async_engine(os.environ['DATABASE_URL'])
    async with engine.connect() as conn:
        await conn.execute(text('SELECT 1'))
    await engine.dispose()

asyncio.run(ping())
" 2>/dev/null; do
    echo "[startup] Banco nao disponivel, tentando novamente em 2s..."
    sleep 2
done
echo "[startup] Banco de dados pronto."

# ── 2. Roda as migracoes ─────────────────────────────────────────────────────
echo "[startup] Aplicando migracoes (alembic upgrade head)..."
alembic upgrade head
echo "[startup] Migracoes aplicadas."

# ── 3. Verifica seed ─────────────────────────────────────────────────────────
if [ -f "$SEED_FILE" ]; then
    echo "[startup] Arquivo de seed encontrado. Verificando videos no banco..."
    COUNT=$(python -c "
import os, asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

async def count():
    engine = create_async_engine(os.environ['DATABASE_URL'])
    async with engine.connect() as conn:
        result = await conn.execute(text('SELECT COUNT(*) FROM videos'))
        print(result.scalar())
    await engine.dispose()

asyncio.run(count())
")
    echo "[startup] Videos no banco: $COUNT"
    if [ "$COUNT" -eq "0" ]; then
        echo "[startup] Banco vazio — aplicando seed..."
        python -m app.harvest seed --file "$SEED_FILE"
        echo "[startup] Seed aplicado com sucesso."
    else
        echo "[startup] Seed ja aplicado, pulando."
    fi
else
    echo "[startup] Arquivo de seed nao encontrado em $SEED_FILE — pulando."
fi

# ── 4. Sobe a API ────────────────────────────────────────────────────────────
echo "[startup] Iniciando API..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
