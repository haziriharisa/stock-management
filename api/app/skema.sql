-- Skema e bazës. Ekzekutohet nga API-ja në nisje; "IF NOT EXISTS" e lejon ekzekutimin e përsëritur.

CREATE TABLE IF NOT EXISTS perdoruesit (
    id            SERIAL PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    roli          TEXT NOT NULL
);
-- Rolet e lejuara. Kufizimi rikrijohet që të përditësohet edhe në një bazë ekzistuese.
ALTER TABLE perdoruesit DROP CONSTRAINT IF EXISTS perdoruesit_roli_check;
ALTER TABLE perdoruesit ADD CONSTRAINT perdoruesit_roli_check
    CHECK (roli IN ('admin', 'menaxher', 'punonjes', 'depoist'));

CREATE TABLE IF NOT EXISTS kategorite (
    id   SERIAL PRIMARY KEY,
    emri TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS produktet (
    id           SERIAL PRIMARY KEY,
    sku          TEXT NOT NULL UNIQUE CHECK (sku ~ '^[A-Z]{3}-[0-9]{3}$'),
    emri         TEXT NOT NULL CHECK (length(emri) BETWEEN 2 AND 100),
    kategoria_id INT  NOT NULL REFERENCES kategorite(id),
    cmimi        NUMERIC(10, 2) NOT NULL CHECK (cmimi > 0),
    stoku        INT  NOT NULL DEFAULT 0 CHECK (stoku >= 0),        -- stoku kurrë negativ
    pragu_min    INT  NOT NULL DEFAULT 10 CHECK (pragu_min >= 0)    -- nën këtë sasi hapet alarm
);

-- Shitjet: nga aplikacioni (ul stokun) dhe nga importi CSV me Spark (historiku).
CREATE TABLE IF NOT EXISTS shitjet (
    id            BIGSERIAL PRIMARY KEY,
    transaksioni  TEXT UNIQUE,                                       -- ID nga CSV; ndalon dyfishimin
    fatura        TEXT NOT NULL,
    produkt_id    INT  NOT NULL REFERENCES produktet(id),
    sasia         INT  NOT NULL CHECK (sasia > 0),
    cmimi         NUMERIC(10, 2) NOT NULL CHECK (cmimi > 0),
    data          TIMESTAMP NOT NULL DEFAULT now(),
    burimi        TEXT NOT NULL CHECK (burimi IN ('aplikacioni', 'importi')),
    perdoruesi_id INT REFERENCES perdoruesit(id)
);
-- Indekset: paneli filtron sipas datës; parashikimi grupon sipas produktit dhe datës.
CREATE INDEX IF NOT EXISTS idx_shitjet_data ON shitjet (data);
CREATE INDEX IF NOT EXISTS idx_shitjet_produkt_data ON shitjet (produkt_id, data);

-- Alarmet: hapen dhe mbyllen nga konsumatori i Kafka-s.
CREATE TABLE IF NOT EXISTS alarmet (
    id         SERIAL PRIMARY KEY,
    produkt_id INT NOT NULL REFERENCES produktet(id) ON DELETE CASCADE,
    stoku      INT NOT NULL,
    hapur      TIMESTAMP NOT NULL DEFAULT now(),
    mbyllur    TIMESTAMP
);
-- Së shumti një alarm i hapur për produkt.
CREATE UNIQUE INDEX IF NOT EXISTS idx_alarmi_hapur ON alarmet (produkt_id) WHERE mbyllur IS NULL;

-- Rezultatet e Spark-ut dhe të ML-së.
CREATE TABLE IF NOT EXISTS refuzimet (
    id      SERIAL PRIMARY KEY,
    skedari TEXT NOT NULL,
    arsyeja TEXT NOT NULL,
    rreshti TEXT NOT NULL,
    koha    TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS parashikimet (
    produkt_id  INT PRIMARY KEY REFERENCES produktet(id) ON DELETE CASCADE,
    sasia_28    NUMERIC(10, 1) NOT NULL,     -- sa njësi pritet të shiten në 28 ditët e ardhshme
    rekomandimi INT NOT NULL,                -- sa të porositen
    klasa_abc   CHAR(1) NOT NULL CHECK (klasa_abc IN ('A', 'B', 'C')),
    krijuar     TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS bashke_blihen (
    produkti_a   INT REFERENCES produktet(id) ON DELETE CASCADE,
    produkti_b   INT REFERENCES produktet(id) ON DELETE CASCADE,
    besueshmeria NUMERIC(5, 3) NOT NULL,
    lift         NUMERIC(6, 2) NOT NULL,
    PRIMARY KEY (produkti_a, produkti_b)
);

CREATE TABLE IF NOT EXISTS ekzekutimet (
    id        SERIAL PRIMARY KEY,
    lloji     TEXT NOT NULL,
    rezultati JSONB NOT NULL,
    koha      TIMESTAMP NOT NULL DEFAULT now()
);
