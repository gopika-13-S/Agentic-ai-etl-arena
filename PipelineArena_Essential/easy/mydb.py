"""The person's own database: they enter the details, pick a table, and it is only read. Details are not saved."""
import os, ssl, tempfile
from contextlib import contextmanager
import sqlalchemy as sa
from easy import upload
from easy.connectors import ConnectorError

KINDS = ["MySQL", "PostgreSQL", "SQLite file"]


@contextmanager
def _engine(kind, host="", port="", name="", user="", password="", secure=True, file_bytes=None):
    path = engine = None
    try:
        if kind == "SQLite file":
            if not file_bytes or len(file_bytes) > upload.MAX_BYTES or not file_bytes.startswith(b"SQLite format 3\x00"):
                raise ConnectorError("Choose a SQLite database file within the size limit.")
            fd, path = tempfile.mkstemp(suffix=".db")
            with os.fdopen(fd, "wb") as f:
                f.write(file_bytes)
            engine = sa.create_engine(sa.engine.URL.create("sqlite", database=path))
        else:
            if not (host and name and user):
                raise ConnectorError("Fill in the server address, database name and username.")
            mysql = kind == "MySQL"
            url = sa.engine.URL.create("mysql+pymysql" if mysql else "postgresql+psycopg2", user, password,
                                       host.strip(), int(port) if str(port).strip() else None, name.strip())
            args = {"connect_timeout": 10}
            if not mysql:
                args["sslmode"] = "require" if secure else "prefer"
            elif secure:
                args["ssl"] = ssl.create_default_context()
            engine = sa.create_engine(url, connect_args=args)
        yield engine
    except ConnectorError:
        raise
    except Exception as e:
        raise ConnectorError(f"Couldn't connect or read. Check the details and try again. ({type(e).__name__})")
    finally:
        if engine is not None:
            engine.dispose()
        if path:
            os.remove(path)


def tables(**details):
    with _engine(**details) as e:
        return sorted(sa.inspect(e).get_table_names())


def read(table, **details):
    """Return the table as an upload result, so the same limits and privacy warnings apply."""
    with _engine(**details) as e:
        t = sa.Table(table, sa.MetaData(), autoload_with=e)
        with e.connect() as con:
            result = con.execute(sa.select(t).limit(upload.MAX_ROWS + 1))
            import pandas as pd
            df = pd.DataFrame(result.fetchall(), columns=list(result.keys()), dtype=object)
    res = upload.load_file("table.csv", df.to_csv(index=False).encode("utf-8"))
    if not res.ok:
        raise ConnectorError(res.error)
    return res
