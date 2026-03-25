import mysql.connector
import clickhouse_connect
from datetime import datetime, timedelta
from config import MYSQL_CONFIG, CLICKHOUSE_CONFIG

BATCH_SIZE = 10000


def get_tables(mysql_conn):
    cursor = mysql_conn.cursor()
    cursor.execute("SHOW TABLES")
    return [t[0] for t in cursor.fetchall()]


def get_last_run(ch_client, table):
    """Get last updated_at from ClickHouse"""
    try:
        query = f"SELECT max(updated_at) FROM {table}"
        result = ch_client.query(query)

        last_run = result.result_rows[0][0]

        if last_run is None:
            return datetime(1970, 1, 1)

        # safety window (avoid missing late data)
        # return last_run - timedelta(minutes=5)
        return last_run

    except Exception as e:
        print(f"[WARN] {table}: fallback last_run ({e})")
        return datetime(1970, 1, 1)


def clean_row(row, columns):
    """Ensure no NULL in non-nullable columns"""
    cleaned = []
    for col in columns:
        val = row.get(col)

        if col == "updated_at" and val is None:
            val = datetime(1970, 1, 1)

        cleaned.append(val)

    return cleaned


def sync_table(mysql_conn, ch_client, table):
    cursor = mysql_conn.cursor(dictionary=True)

    try:
        last_run = get_last_run(ch_client, table)
        print(f"{table}: last_run = {last_run}")

        query = f"""
            SELECT *
            FROM {table}
            WHERE updated_at > %s
            ORDER BY updated_at
        """

        cursor.execute(query, (last_run,))
        columns = [col[0] for col in cursor.description]

        while True:
            rows = cursor.fetchmany(BATCH_SIZE)

            if not rows:
                break

            data = [clean_row(row, columns) for row in rows]

            ch_client.insert(
                table,
                data,
                column_names=columns
            )

            last_run = rows[-1]["updated_at"]

            print(f"{table}: inserted {len(rows)} rows, last_run={last_run}")

    except Exception as e:
        print(f"[ERROR] {table}: {e}")


def main():
    mysql_conn = mysql.connector.connect(**MYSQL_CONFIG)
    ch_client = clickhouse_connect.get_client(**CLICKHOUSE_CONFIG)

    tables = get_tables(mysql_conn)

    for table in tables:
        print(f"\n=== Syncing {table} ===")
        sync_table(mysql_conn, ch_client, table)


if __name__ == "__main__":
    main()