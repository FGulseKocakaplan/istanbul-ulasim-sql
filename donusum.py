"""İBB Saatlik Toplu Ulaşım Veri Seti'nin Temmuz 2024 CSV dosyasını haftalık Parquet dosyalarına dönüştürür.

Orijinal CSV yaklaşık 1,75 GB olduğu için GitHub'a doğrudan yüklenememektedir.
Veri, satır ya da değer kaybı olmadan sütun tipleri düzeltilerek (tarih, saat ve sayılar)
sıkıştırılmış Parquet biçimine çevrilmiş ve 5 parçaya bölünmüştür.

Kaynak: İBB Açık Veri Portalı, "Saatlik Toplu Ulaşım Veri Seti", hourly_transportation_202407.csv
Kullanım: python donusum.py hourly_transportation_202407.csv
"""
import sys

import duckdb

csv_yolu = sys.argv[1]
con = duckdb.connect()

con.execute(f"""
CREATE TABLE ulasim AS
SELECT
    CAST(transition_date AS DATE)       AS transition_date,
    CAST(transition_hour AS TINYINT)    AS transition_hour,
    CAST(transport_type_id AS TINYINT)  AS transport_type_id,
    road_type, line, transfer_type,
    CAST(number_of_passage AS INTEGER)  AS number_of_passage,
    CAST(number_of_passenger AS INTEGER) AS number_of_passenger,
    product_kind, transaction_type_desc, town, line_name, station_poi_desc_cd
FROM read_csv('{csv_yolu}', header = true, all_varchar = true)
""")

parcalar = [("01", "07"), ("08", "14"), ("15", "21"), ("22", "28"), ("29", "31")]
for i, (bas, son) in enumerate(parcalar, start=1):
    con.execute(f"""
    COPY (
        SELECT * FROM ulasim
        WHERE transition_date BETWEEN DATE '2024-07-{bas}' AND DATE '2024-07-{son}'
        ORDER BY transition_date, transition_hour, line
    ) TO 'ulasim_2024_07_hafta{i}.parquet' (FORMAT parquet, COMPRESSION zstd, COMPRESSION_LEVEL 19)
    """)

# Kontrol: parçaların toplamı orijinal veriyle aynı olmalı
print(con.execute("SELECT COUNT(*), SUM(number_of_passenger) FROM read_parquet('ulasim_2024_07_hafta*.parquet')").fetchall())
print(con.execute("SELECT COUNT(*), SUM(number_of_passenger) FROM ulasim").fetchall())
