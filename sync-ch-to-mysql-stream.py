import os
import mysql.connector
import clickhouse_connect
from config import MYSQL_CONFIG, CLICKHOUSE_CONFIG

BATCH_SIZE = int(os.getenv("BATCH_SIZE", "5000"))

# ENV
TABLE = os.getenv("TABLE")
DEST_TABLE = os.getenv("DEST_TABLE", TABLE)
WHERE_CLAUSE = os.getenv("WHERE_CLAUSE", "")


def build_query(table):
    query = f"SELECT * FROM `{table}`"
    if WHERE_CLAUSE:
        query += f" WHERE {WHERE_CLAUSE}"
    return query


def insert_batch(mysql_conn, dest_table, columns, rows):
    cursor = mysql_conn.cursor()

    cols = ", ".join(f"`{c}`" for c in columns)
    placeholders = ", ".join(["%s"] * len(columns))

    sql = f"""
        INSERT IGNORE INTO `{dest_table}` ({cols})
        VALUES ({placeholders})
    """

    data = [tuple(row) for row in rows]

    cursor.executemany(sql, data)
    mysql_conn.commit()
    cursor.close()


def sync_table(ch_client, mysql_conn, table, dest_table):
    try:
        query = build_query(table)
        print(f"Running query: {query}")

        # ✅ STREAMING query
        stream = ch_client.query(query, settings={"max_block_size": BATCH_SIZE})

        columns = stream.column_names
        batch = []
        batch_count = 0
        total_inserted = 0

        for row in stream.result_rows:
            batch.append(row)

            if len(batch) >= BATCH_SIZE:
                insert_batch(mysql_conn, dest_table, columns, batch)

                batch_count += 1
                total_inserted += len(batch)

                print(f"{table}: batch={batch_count}, inserted={len(batch)}")

                batch = []  # reset

        # insert remaining
        if batch:
            insert_batch(mysql_conn, dest_table, columns, batch)
            batch_count += 1
            total_inserted += len(batch)
            print(f"{table}: batch={batch_count}, inserted={len(batch)}")

        print(f"[DONE] {table}: total_inserted={total_inserted}")

    except Exception as e:
        print(f"[ERROR] {table}: {e}")


def main():
    if not TABLE:
        print("[ERROR] TABLE env is required")
        return

    ch_client = clickhouse_connect.get_client(**CLICKHOUSE_CONFIG)
    mysql_conn = mysql.connector.connect(**MYSQL_CONFIG)

    print(f"=== ClickHouse → MySQL Sync ===")
    print(f"SOURCE TABLE={TABLE}")
    print(f"DEST TABLE={DEST_TABLE}")
    print(f"BATCH_SIZE={BATCH_SIZE}")
    print(f"WHERE={WHERE_CLAUSE or 'NONE'}")

    sync_table(ch_client, mysql_conn, TABLE, DEST_TABLE)

    mysql_conn.close()
    ch_client.close()


if __name__ == "__main__":
    main()