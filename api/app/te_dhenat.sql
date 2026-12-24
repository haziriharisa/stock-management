-- Të dhëna SINTETIKE fillestare: kategoritë dhe produktet. Ekzekutohet vetëm kur baza është bosh.

INSERT INTO kategorite (emri) VALUES
    ('Ushqimore'), ('Pije'), ('Bulmet'), ('Ëmbëlsira'), ('Higjienë'), ('Pastrim');

INSERT INTO produktet (sku, emri, kategoria_id, cmimi, stoku, pragu_min)
SELECT p.sku, p.emri, k.id, p.cmimi, p.stoku, p.pragu
FROM (VALUES
    ('USH-001', 'Miell 1 kg',               'Ushqimore', 0.85, 120, 30),
    ('USH-002', 'Sheqer 1 kg',              'Ushqimore', 1.15,  90, 30),
    ('USH-003', 'Oriz 1 kg',                'Ushqimore', 1.70,  60, 20),
    ('USH-004', 'Makarona 500 g',           'Ushqimore', 0.80, 150, 30),
    ('USH-005', 'Salcë domatesh 700 g',     'Ushqimore', 1.20,  12, 20),
    ('PIJ-001', 'Ujë 1.5 L',                'Pije',      0.45, 300, 60),
    ('PIJ-002', 'Lëng portokalli 1 L',      'Pije',      1.45,  70, 20),
    ('PIJ-003', 'Kafe e bluar 250 g',       'Pije',      2.95,  40, 15),
    ('PIJ-004', 'Çaj mali 50 g',            'Pije',      1.50,  35, 10),
    ('BUL-001', 'Qumësht 1 L',              'Bulmet',    1.10, 140, 40),
    ('BUL-002', 'Kos 500 g',                'Bulmet',    0.95,  25, 30),
    ('BUL-003', 'Djathë i bardhë 400 g',    'Bulmet',    3.80,  30, 10),
    ('BUL-004', 'Vezë 10 copë',             'Bulmet',    1.90,  80, 20),
    ('EMB-001', 'Çokollatë 100 g',          'Ëmbëlsira', 1.20, 110, 25),
    ('EMB-002', 'Biskota 200 g',            'Ëmbëlsira', 1.05,  90, 20),
    ('EMB-003', 'Mjaltë 500 g',             'Ëmbëlsira', 7.00,  15,  5),
    ('HIG-001', 'Sapun i lëngshëm 500 ml',  'Higjienë',  1.70,  45, 10),
    ('HIG-002', 'Pastë dhëmbësh 75 ml',     'Higjienë',  1.60,  50, 15),
    ('HIG-003', 'Brushë dhëmbësh',          'Higjienë',  1.10,   8, 10),
    ('HIG-004', 'Letër higjienike 8 copë',  'Higjienë',  2.60,  60, 15),
    ('PAS-001', 'Detergjent rrobash 3 kg',  'Pastrim',   6.50,  25, 10),
    ('PAS-002', 'Zbutës rrobash 2 L',       'Pastrim',   3.00,  20, 10),
    ('PAS-003', 'Detergjent enësh 1 L',     'Pastrim',   1.60,  55, 15),
    ('PAS-004', 'Qese mbeturinash 20 copë', 'Pastrim',   1.25,  40, 10)
) AS p (sku, emri, kategoria, cmimi, stoku, pragu)
JOIN kategorite k ON k.emri = p.kategoria;
