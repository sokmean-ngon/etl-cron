import mysql.connector
import clickhouse_connect
import os
from config import MYSQL_CONFIG, CLICKHOUSE_CONFIG

BATCH_SIZE = 10000

# env inputs (DigitalOcean friendly)
TARGET_TABLE = os.getenv("TABLE", "report_tickets")
COLUMN_VALUE = os.getenv("COLUMN_VALUE", "202401")  # format: YYYY-MM
COLUMN = os.getenv("COLUMN", "report_in_month")  # or in_month


def full_load_table_by_month(mysql_conn, ch_client, table, month, column):
    cursor = mysql_conn.cursor(dictionary=True)

    print(f"Loading {table} for {column} = {month}")

    query = f"""
        SELECT *
        FROM {table}
        WHERE {column} = %s
    """

    cursor.execute(query, (month,))

    columns = [col[0] for col in cursor.description]  # ✅ get column order

    while True:
        rows = cursor.fetchmany(BATCH_SIZE)

        if not rows:
            break

        # ✅ convert dict → list in correct column order
        data = [[row[col] for col in columns] for row in rows]

        ch_client.insert(
            table,
            data,
            column_names=columns
        )

        print(f"{table}: inserted {len(rows)} rows")


def main():
    mysql_conn = mysql.connector.connect(**MYSQL_CONFIG)
    ch_client = clickhouse_connect.get_client(**CLICKHOUSE_CONFIG)

    full_load_table_by_month(
        mysql_conn,
        ch_client,
        TARGET_TABLE,
        COLUMN_VALUE,
        COLUMN
    )


if __name__ == "__main__":
    main()