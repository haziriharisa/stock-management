"""Gjeneron të dhëna SINTETIKE të shitjeve (CSV) për 365 ditë.

Me të njëjtën `seed` jep gjithmonë të njëjtat të dhëna. Rreth 2% e rreshtave prishen me qëllim
(fushë bosh, datë e gabuar, sasi negative, SKU e panjohur, dyfishim), që ETL-ja të ketë çfarë të pastrojë.
"""
import csv
import random
from datetime import date, datetime, timedelta

KOKA = ["transaksioni", "fatura", "data", "sku", "sasia", "cmimi"]
# Kush blen A, me këtë probabilitet blen edhe B (FP-Growth duhet t'i gjejë)
BASHKE = {"PIJ-003": ("USH-002", 0.45), "USH-004": ("USH-005", 0.40), "PAS-001": ("PAS-002", 0.50),
          "HIG-002": ("HIG-003", 0.35)}
DITA_E_JAVES = [0.9, 0.9, 0.95, 1.0, 1.2, 1.35, 0.7]     # e hënë ... e diel


def gjenero(produktet: dict[str, float], skedari: str, dite: int = 365, fatura_ne_dite: int = 80,
            seed: int = 42) -> int:
    """produktet: {sku: çmimi}. Kthen numrin e rreshtave të shkruar."""
    rng = random.Random(seed)
    skut = sorted(produktet)
    peshat = [1 / (i + 2) for i in range(len(skut))]        # disa produkte shiten shumë më tepër se të tjerët
    rng.shuffle(peshat)
    fundi = date.today() - timedelta(days=1)
    tx = fatura = 0
    with open(skedari, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(KOKA)
        for i in range(dite):
            dita = fundi - timedelta(days=dite - 1 - i)
            rritja = 1 + 0.2 * i / dite                      # trend i lehtë rritës
            for _ in range(round(fatura_ne_dite * DITA_E_JAVES[dita.weekday()] * rritja * rng.uniform(0.85, 1.15))):
                fatura += 1
                koha = datetime(dita.year, dita.month, dita.day, rng.randint(8, 20), rng.randint(0, 59))
                shporta = set(rng.choices(skut, peshat, k=rng.choice([1, 1, 2, 2, 3])))
                for sku in list(shporta):
                    partneri, p = BASHKE.get(sku, (None, 0))
                    if partneri and rng.random() < p:
                        shporta.add(partneri)
                for sku in sorted(shporta):
                    tx += 1
                    rreshti = [f"T{tx:07d}", f"F{fatura:06d}", koha.strftime("%Y-%m-%d %H:%M:%S"), sku,
                               str(rng.choice([1, 1, 1, 2, 2, 3])), f"{produktet[sku]:.2f}"]
                    prish(rng, rreshti, w)
                    w.writerow(rreshti)
    return tx


def prish(rng: random.Random, r: list[str], w) -> None:
    x = rng.random()
    if x < 0.004:
        w.writerow(r)                       # i njëjti transaksion dy herë
    elif x < 0.007:
        r[3] = ""                           # fushë bosh
    elif x < 0.010:
        r[2] = "2026-13-45 10:00:00"        # datë e pamundur
    elif x < 0.014:
        r[4] = rng.choice(["-2", "0", "dy"])
    elif x < 0.017:
        r[5] = rng.choice(["0", "abc"])
    elif x < 0.020:
        r[3] = "XXX-999"                    # produkt që nuk ekziston
    elif x < 0.030:
        r[3] = f" {r[3].lower()} "          # i rregullueshëm: shkronja të vogla dhe hapësira
    elif x < 0.040:
        r[2] = datetime.strptime(r[2], "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")    # format evropian
    elif x < 0.050:
        r[5] = r[5].replace(".", ",")       # presje dhjetore
