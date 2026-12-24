"""Matja e performancës: pyetja e panelit (30 ditë) me indeks dhe pa indeks.

Nisja: docker compose exec api python -m app.matja
Indeksi fshihet brenda një transaksioni që kthehet mbrapsht (ROLLBACK), pra baza nuk ndryshon.
"""
import re
import statistics

from app.db import lidhu

PYETJA = """
    EXPLAIN (ANALYZE, FORMAT TEXT)
    SELECT s.data::date, SUM(s.sasia * s.cmimi)
    FROM shitjet s
    WHERE s.data >= (SELECT max(data) FROM shitjet) - interval '30 days'
    GROUP BY 1"""


def mat(conn, here: int = 7) -> tuple[float, str]:
    kohet, plani = [], ""
    for _ in range(here):
        rreshtat = [r["QUERY PLAN"] for r in conn.execute(PYETJA).fetchall()]
        kohet.append(float(re.search(r"Execution Time: ([\d.]+)", rreshtat[-1]).group(1)))
        plani = "\n".join(rreshtat)
    return statistics.median(kohet), plani


def main() -> None:
    with lidhu() as conn:
        n = conn.execute("SELECT count(*) AS n FROM shitjet").fetchone()["n"]
        print(f"Rreshta në tabelën shitjet: {n}\n")
        me, plani_me = mat(conn)
        conn.autocommit = False
        conn.execute("DROP INDEX idx_shitjet_data")
        pa, plani_pa = mat(conn)
        conn.rollback()     # indeksi kthehet
        print(f"Me indeks:  {me:8.2f} ms   ({'Index' if 'Index' in plani_me else 'Seq'} Scan)")
        print(f"Pa indeks:  {pa:8.2f} ms   ({'Index' if 'Index' in plani_pa else 'Seq'} Scan)")
        print(f"Përshpejtimi: {pa / me:.1f} herë\n\nPlani me indeks:\n{plani_me}")


if __name__ == "__main__":
    main()
