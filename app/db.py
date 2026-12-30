import json
import os

import psycopg2
from psycopg2.extras import RealDictCursor


def get_conn():
    return psycopg2.connect(os.environ["DATABASE_URL"])


def init_db():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS companies (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                website TEXT UNIQUE NOT NULL,
                status TEXT DEFAULT 'PENDING',
                updated_at TIMESTAMP DEFAULT NOW()
            );
            CREATE TABLE IF NOT EXISTS signals (
                id SERIAL PRIMARY KEY,
                company_id INT REFERENCES companies(id) ON DELETE CASCADE,
                source_type TEXT NOT NULL,
                source_url TEXT,
                payload JSONB,
                success BOOLEAN NOT NULL,
                error_message TEXT,
                fetched_at TIMESTAMP DEFAULT NOW()
            );
            CREATE TABLE IF NOT EXISTS verdicts (
                id SERIAL PRIMARY KEY,
                company_id INT REFERENCES companies(id) ON DELETE CASCADE,
                fit_call TEXT NOT NULL,
                confidence INT NOT NULL,
                reasoning TEXT NOT NULL,
                evidence JSONB NOT NULL,
                follow_up_question TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT NOW()
            );
        """)
        conn.commit()


def upsert_company(name: str, website: str, status: str = "PROCESSING") -> int:
    clean_url = website.strip().rstrip("/").lower() if website else f"no-url://{name.strip().lower()}"
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO companies (name, website, status, updated_at)
            VALUES (%s, %s, %s, NOW())
            ON CONFLICT (website)
            DO UPDATE SET name = EXCLUDED.name, status = EXCLUDED.status, updated_at = NOW()
            RETURNING id;
            """,
            (name, clean_url, status),
        )
        company_id = cur.fetchone()[0]
        conn.commit()
        return company_id


def save_signal(company_id: int, source_type: str, source_url: str, payload: dict, success: bool, error: str | None = None):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO signals (company_id, source_type, source_url, payload, success, error_message)
            VALUES (%s, %s, %s, %s, %s, %s);
            """,
            (company_id, source_type, source_url, json.dumps(payload), success, error),
        )
        conn.commit()


def save_verdict(company_id: int, verdict: dict):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO verdicts (company_id, fit_call, confidence, reasoning, evidence, follow_up_question)
            VALUES (%s, %s, %s, %s, %s, %s);
            """,
            (
                company_id,
                verdict["fit_call"],
                verdict["confidence"],
                verdict["reasoning"],
                json.dumps(verdict["evidence"]),
                verdict["follow_up_question"],
            ),
        )
        cur.execute("UPDATE companies SET status = 'DONE', updated_at = NOW() WHERE id = %s;", (company_id,))
        conn.commit()


def fetch_all_results():
    with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT c.id, c.name, c.website, c.status, c.updated_at,
                   v.fit_call, v.confidence, v.reasoning, v.evidence, v.follow_up_question
            FROM companies c
            LEFT JOIN LATERAL (
                SELECT * FROM verdicts WHERE company_id = c.id ORDER BY created_at DESC LIMIT 1
            ) v ON TRUE
            ORDER BY c.updated_at DESC;
        """)
        return cur.fetchall()


def fetch_company_signals(company_id: int):
    with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            "SELECT source_type, source_url, payload, success, error_message, fetched_at FROM signals WHERE company_id = %s ORDER BY fetched_at DESC;",
            (company_id,),
        )
        return cur.fetchall()