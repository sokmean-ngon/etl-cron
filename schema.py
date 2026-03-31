import mysql.connector
import clickhouse_connect
from config import MYSQL_CONFIG, CLICKHOUSE_CONFIG


def map_mysql_to_clickhouse(mysql_type):
    mysql_type = mysql_type.lower()

    if "bigint" in mysql_type:
        return "Int64"
    elif "int" in mysql_type:
        return "Int32"
    elif "float" in mysql_type or "double" in mysql_type:
        return "Float64"
    elif "decimal" in mysql_type:
        return "Float64"
    elif "datetime" in mysql_type or "timestamp" in mysql_type:
        return "DateTime"
    elif "date" in mysql_type:
        return "Date"
    elif "text" in mysql_type or "varchar" in mysql_type or "char" in mysql_type:
        return "String"
    elif "json" in mysql_type:
        return "String"
    else:
        return "String"


def create_table(mysql_cursor, ch_client, table):
    mysql_cursor.execute(f"SHOW COLUMNS FROM `{table}`")
    columns = mysql_cursor.fetchall()

    ch_columns = []
    has_id = False
    has_updated_at = False

    for col in columns:
        name = col[0]
        col_type = col[1]
        is_nullable = col[2] == "YES"

        ch_type = map_mysql_to_clickhouse(col_type)

        # 🔥 FORCE updated_at to be NOT NULL
        if name == "updated_at":
            ch_type = "DateTime"
            has_updated_at = True
        else:
            if is_nullable:
                ch_type = f"Nullable({ch_type})"

        if name == "id":
            has_id = True

        ch_columns.append(f"{name} {ch_type}")

    if not has_id or not has_updated_at:
        print(f"[SKIP] {table}: missing id or updated_at")
        return

    ddl = f"""
    CREATE TABLE IF NOT EXISTS `{table}` (
        {', '.join(ch_columns)}
    )
    ENGINE = ReplacingMergeTree(updated_at)
    ORDER BY (id)
    """

    print(f"[CREATE] {table}")
    ch_client.command(ddl)


def main():
    mysql_conn = mysql.connector.connect(**MYSQL_CONFIG)
    ch_client = clickhouse_connect.get_client(**CLICKHOUSE_CONFIG)

    mysql_cursor = mysql_conn.cursor()
    mysql_cursor.execute("SHOW TABLES")
    tables = [t[0] for t in mysql_cursor.fetchall()]

    for table in tables:
        try:
            create_table(mysql_cursor, ch_client, table)
        except Exception as e:
            print(f"[ERROR] {table}: {e}")


if __name__ == "__main__":
    main()