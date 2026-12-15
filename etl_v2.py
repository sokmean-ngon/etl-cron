import os
import mysql.connector
import clickhouse_connect
from datetime import datetime
from config import MYSQL_CONFIG, CLICKHOUSE_CONFIG

BATCH_SIZE = 10000

BATCH_COUNT = int(os.getenv("BATCH_COUNT", "0"))  # 0 = unlimited

# ENV: tables using ID-based sync
ID_BASED_TABLES = set(
    t.strip() for t in os.getenv("ID_BASED_TABLES", "").split(",") if t.strip()
)

def get_tables(mysql_conn):
    cursor = mysql_conn.cursor()
    cursor.execute("SHOW TABLES")
    return [t[0] for t in cursor.fetchall()]

def get_clickhouse_tables(ch_client):
    result = ch_client.query("SHOW TABLES")
    return set(row[0] for row in result.result_rows)

def get_last_run(ch_client, table):
    """Get last updated_at from ClickHouse"""
    try:
        result = ch_client.query(f"SELECT max(updated_at) FROM `{table}`")
        last_run = result.result_rows[0][0]

        if last_run is None:
            return datetime(1970, 1, 1)

        return last_run

    except Exception as e:
        print(f"[WARN] {table}: fallback last_run ({e})")
        return datetime(1970, 1, 1)


def get_last_id(ch_client, table):
    """Get last id from ClickHouse"""
    try:
        result = ch_client.query(f"SELECT max(id) FROM `{table}`")
        last_id = result.result_rows[0][0]

        return last_id or 0

    except Exception as e:
        print(f"[WARN] {table}: fallback last_id ({e})")
        return 0


def clean_row(row, columns):
    cleaned = []
    for col in columns:
        val = row.get(col)

        if col == "updated_at" and val is None:
            val = datetime(1970, 1, 1)

        cleaned.append(val)

    return cleaned


def sync_table(mysql_conn, ch_client, table):
    cursor = mysql_conn.cursor(dictionary=True, buffered=False)

    try:
        # your existing logic here
        use_id = table in ID_BASED_TABLES

        if use_id:
            last_id = get_last_id(ch_client, table)
            print(f"{table}: using ID mode, last_id = {last_id}")
        else:
            last_run = get_last_run(ch_client, table)
            print(f"{table}: using updated_at mode, last_run = {last_run}")

        batch_counter = 0
        total_rows = 0

        while True:
            if BATCH_COUNT > 0 and batch_counter >= BATCH_COUNT:
                print(f"[STOP] Reached BATCH_COUNT={BATCH_COUNT}")
                break

            if use_id:
                query = f"""
                    SELECT *
                    FROM `{table}`
                    WHERE id > %s
                    ORDER BY id
                    LIMIT %s
                """
                cursor.execute(query, (last_id, BATCH_SIZE))
            else:
                query = f"""
                    SELECT *
                    FROM `{table}`
                    WHERE (
                        updated_at > %s
                        OR (
                            updated_at = %s
                            AND id > %s
                        )
                    )
                    ORDER BY updated_at, id
                    LIMIT %s
                """
                cursor.execute(query, (last_run, BATCH_SIZE))

            rows = cursor.fetchmany(BATCH_SIZE)

            if not rows:
                break

            columns = cursor.column_names
            data = [clean_row(row, columns) for row in rows]

            ch_client.insert(
                table,
                data,
                column_names=columns
            )

            batch_counter += 1
            total_rows += len(rows)

            if use_id:
                last_id = rows[-1]["id"]
                print(f"{table}: batch={batch_counter}, rows={len(rows)}, last_id={last_id}")
            else:
                last_run = rows[-1]["updated_at"]
                print(f"{table}: batch={batch_counter}, rows={len(rows)}, last_run={last_run}")

        print(f"[DONE] {table}: total_rows={total_rows}, batches={batch_counter}")

    except Exception as e:
        print(f"[ERROR] {table}: {e}")

    finally:
        # ✅ VERY IMPORTANT: always release MySQL resources
        cursor.close()


def main():
    mysql_conn = mysql.connector.connect(**MYSQL_CONFIG)
    ch_client = clickhouse_connect.get_client(**CLICKHOUSE_CONFIG)

    # source tables
    mysql_tables = set(get_tables(mysql_conn))

    # destination tables
    ch_tables = get_clickhouse_tables(ch_client)

    # only sync tables existing in ClickHouse
    tables = mysql_tables.intersection(ch_tables)

    print(f"Total MySQL tables: {len(mysql_tables)}")
    print(f"Total ClickHouse tables: {len(ch_tables)}")
    print(f"Tables to sync: {len(tables)}")

    for table in tables:
        print(f"\n=== Syncing {table} ===")
        sync_table(mysql_conn, ch_client, table)


if __name__ == "__main__":
    main()

