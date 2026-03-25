import os

MYSQL_CONFIG = {
    "host": os.getenv("MYSQL_HOST"),
    "port": int(os.getenv("MYSQL_PORT", 3306)),
    "user": os.getenv("MYSQL_USER"),
    "password": os.getenv("MYSQL_PASSWORD"),
    "database": os.getenv("MYSQL_DB"),
}

CLICKHOUSE_CONFIG = {
    "host": os.getenv("CH_HOST"),
    "port": int(os.getenv("CH_PORT", 8123)),
    "username": os.getenv("CH_USER", "default"),
    "password": os.getenv("CH_PASSWORD", ""),
    "database": os.getenv("CH_DB"),
}