"""Load data/*.csv.gz into Postgres.   uv run python -m server.load"""

import gzip

import psycopg
import yaml

from server.config import DATA, OWNER_DSN, ROOT

TABLES = ["entity", "alias", "link", "listing"]


def main():
    with psycopg.connect(OWNER_DSN) as db:
        db.execute((ROOT / "server/schema.sql").read_text())
        for table in TABLES:
            with gzip.open(DATA / f"{table}.csv.gz", "rb") as f, db.cursor().copy(f"COPY {table} FROM STDIN (FORMAT csv, HEADER)") as out:
                while chunk := f.read(1 << 20):
                    out.write(chunk)
        for extra in yaml.safe_load((ROOT / "cases/extra.yaml").read_text()):
            db.execute("INSERT INTO entity VALUES (%(id)s, %(name)s, 'company', %(country)s, false)", extra)
            db.execute("INSERT INTO alias VALUES (%(id)s, %(name)s)", extra)
            for link in extra["owners"]:
                db.execute(
                    "INSERT INTO link VALUES (%(owner)s, %(asset)s, %(share)s, true, %(since)s, %(source)s)",
                    link | {"asset": extra["id"]},
                )
        db.execute("CREATE INDEX ON alias (entity); CREATE INDEX ON link (asset); CREATE INDEX ON listing (entity)")
        counts = {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES}
    with psycopg.connect(OWNER_DSN, autocommit=True) as db:
        db.execute("ANALYZE")
    print(counts)


if __name__ == "__main__":
    main()
