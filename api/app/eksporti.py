"""Raporte CSV me tituj në shqip dhe kodim UTF-8 për Excel."""
import csv
from io import StringIO

from fastapi import Response


def fusha_csv(vlera):
    # Excel mund t'i interpretojë disa tekste si formula.
    if isinstance(vlera, str) and vlera.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + vlera
    return vlera


def eksporto_csv(emri, kolonat, rreshtat):
    skedari = StringIO(newline="")
    shkruesi = csv.writer(skedari)
    shkruesi.writerow(kolonat.values())
    for r in rreshtat:
        shkruesi.writerow([fusha_csv(r[k]) for k in kolonat])
    return Response(skedari.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{emri}.csv"'})
