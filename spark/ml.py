"""Machine Learning me scikit-learn:
1. PARASHIKIMI: sa njësi do të shitet secili produkt në 28 ditët e ardhshme (regresion linear).
2. KLASIFIKIMI ABC: A = produktet që sjellin 80% të të ardhurave, B = 15% e radhës, C = pjesa tjetër.
3. REKOMANDIMI: sa të porositen = parashikimi + pragu minimal − stoku aktual.
"""
import math

import numpy as np
import pandas as pd
import psycopg
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error

HORIZONTI = 28      # ditë përpara
HISTORIA = 90       # sa ditë mbrapa shikon modeli


def tabela_ditore(shitjet: pd.DataFrame, produktet: list[int]) -> np.ndarray:
    """Matricë [produkt × ditë] me njësitë e shitura; ditët pa shitje = 0."""
    shitjet = shitjet.assign(dita=pd.to_datetime(shitjet["dita"]))
    ditet = pd.date_range(shitjet["dita"].min(), shitjet["dita"].max())
    tabela = shitjet.pivot_table(index="produkt_id", columns="dita", values="sasia", aggfunc="sum")
    return tabela.reindex(index=produktet, columns=ditet).fillna(0).to_numpy()


def vecorite(tabela: np.ndarray, t: int) -> np.ndarray:
    """Veçoritë në ditën t (vetëm e kaluara): mesatarja e 7, 28 dhe 90 ditëve të fundit."""
    return np.column_stack([tabela[:, t - 7:t].mean(axis=1), tabela[:, t - 28:t].mean(axis=1),
                            tabela[:, t - HISTORIA:t].mean(axis=1)])


def shembujt(tabela: np.ndarray, pikat: range) -> tuple[np.ndarray, np.ndarray]:
    """Për çdo pikë kohore t: X = veçoritë para t, y = shitjet totale në 28 ditët pas t."""
    X = np.vstack([vecorite(tabela, t) for t in pikat])
    y = np.concatenate([tabela[:, t:t + HORIZONTI].sum(axis=1) for t in pikat])
    return X, y


def parashiko(tabela: np.ndarray) -> tuple[np.ndarray, dict]:
    n = tabela.shape[1]
    if n < HISTORIA + 2 * HORIZONTI:
        raise ValueError(f"Duhen së paku {HISTORIA + 2 * HORIZONTI} ditë histori, ka vetëm {n}")
    testi = n - HORIZONTI                     # 28 ditët e fundit nuk përdoren për trajnim
    X_train, y_train = shembujt(tabela, range(HISTORIA, testi - HORIZONTI + 1, 7))
    X_test, y_test = shembujt(tabela, range(testi, testi + 1))

    modeli = LinearRegression().fit(X_train, y_train)
    gabimi_modelit = mean_absolute_error(y_test, modeli.predict(X_test).clip(min=0))
    gabimi_bazes = mean_absolute_error(y_test, X_test[:, 1] * HORIZONTI)    # baza: mesatarja 28 ditë × 28

    # Modeli final trajnohet me të gjitha të dhënat dhe parashikon 28 ditët pas sotit
    X_all, y_all = shembujt(tabela, range(HISTORIA, n - HORIZONTI + 1, 7))
    modeli = LinearRegression().fit(X_all, y_all)
    parashikimi = modeli.predict(vecorite(tabela, n)).clip(min=0)
    return parashikimi, {"modeli": "LinearRegression", "shembuj_trajnimi": len(y_train),
                         "mae_modeli": round(float(gabimi_modelit), 2),
                         "mae_baza_mesatarja_28": round(float(gabimi_bazes), 2),
                         "koeficientet": [round(float(c), 2) for c in modeli.coef_]}


def klasa_abc(te_ardhurat: pd.Series) -> pd.Series:
    """te_ardhurat: indeksi = produkt_id. Kthen 'A', 'B' ose 'C' për çdo produkt."""
    renditura = te_ardhurat.sort_values(ascending=False)
    para = (renditura.cumsum() - renditura) / max(renditura.sum(), 1e-9)    # pjesa e produkteve para këtij
    klasat = np.select([renditura <= 0, para < 0.80, para < 0.95], ["C", "A", "B"], "C")
    return pd.Series(klasat, index=renditura.index).reindex(te_ardhurat.index)


def rekomandimi(parashikimi: float, pragu: int, stoku: int) -> int:
    return max(0, math.ceil(parashikimi + pragu - stoku))


def ekzekuto(conn: psycopg.Connection) -> dict:
    produktet = pd.DataFrame(conn.execute("SELECT id, stoku, pragu_min FROM produktet ORDER BY id").fetchall())
    shitjet = pd.DataFrame(conn.execute("""
        SELECT produkt_id, data::date AS dita, SUM(sasia) AS sasia, SUM(sasia * cmimi)::float AS vlera
        FROM shitjet WHERE data < current_date GROUP BY 1, 2""").fetchall())
    if shitjet.empty:
        raise ValueError("Nuk ka shitje për trajnim")

    parashikimi, metrikat = parashiko(tabela_ditore(shitjet, produktet["id"].tolist()))
    te_ardhurat = shitjet.groupby("produkt_id")["vlera"].sum().reindex(produktet["id"]).fillna(0)
    abc = klasa_abc(te_ardhurat)

    with conn.transaction():
        conn.execute("DELETE FROM parashikimet")
        for p, sasia in zip(produktet.itertuples(), parashikimi):
            conn.execute("""INSERT INTO parashikimet (produkt_id, sasia_28, rekomandimi, klasa_abc)
                            VALUES (%s, %s, %s, %s)""",
                         (p.id, round(float(sasia), 1), rekomandimi(sasia, p.pragu_min, p.stoku), abc[p.id]))
    metrikat["klasat_abc"] = abc.value_counts().sort_index().to_dict()
    return metrikat
