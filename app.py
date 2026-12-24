"""İstanbul Toplu Ulaşım Panosu (Temmuz 2024)

İBB Açık Veri Portalı'nın Saatlik Toplu Ulaşım Veri Seti üzerinde SQL (DuckDB) ile
hazırlanmış etkileşimli bir analiz panosu.
"""
import glob

import duckdb
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="İstanbul Toplu Ulaşım Panosu", page_icon="🚇", layout="wide")

# Veri dosyaları reponun ana dizininde ya da data/ klasöründe olabilir
DOSYALAR = sorted(glob.glob("ulasim_2024_07_hafta*.parquet")) or sorted(glob.glob("data/ulasim_2024_07_hafta*.parquet"))

TUR_ADI = {"OTOYOL": "Karayolu", "RAYLI": "Raylı sistem", "DENİZ": "Deniz"}


@st.cache_resource
def baglanti():
    con = duckdb.connect()
    liste = ", ".join(f"'{d}'" for d in DOSYALAR)
    con.execute(f"CREATE VIEW yolculuk AS SELECT * FROM read_parquet([{liste}])")
    return con


@st.cache_data
def sql(sorgu: str):
    return baglanti().execute(sorgu).df()


def sorguyu_goster(sorgu: str):
    with st.expander("Bu grafiği üreten SQL sorgusu"):
        st.code(sorgu.strip(), language="sql")


# ---------------- Kenar çubuğu: filtreler ----------------
st.sidebar.header("Filtreler")
turler = st.sidebar.multiselect(
    "Ulaşım türü", options=list(TUR_ADI), default=list(TUR_ADI), format_func=lambda t: TUR_ADI[t]
)
gun_tipi = st.sidebar.radio("Günler", ["Tüm günler", "Hafta içi", "Hafta sonu"])
st.sidebar.caption(
    "Veri: İBB Açık Veri Portalı, Saatlik Toplu Ulaşım Veri Seti, Temmuz 2024 (17,7 milyon satır). "
    "Yolculuk sayısı, karta yapılan her okutmayı ifade eder."
)

if not turler:
    st.warning("En az bir ulaşım türü seçin.")
    st.stop()

kosul_tur = "road_type IN (" + ", ".join(f"'{t}'" for t in turler) + ")"
kosul_gun = {
    "Tüm günler": "TRUE",
    "Hafta içi": "isodow(transition_date) <= 5",
    "Hafta sonu": "isodow(transition_date) >= 6",
}[gun_tipi]
KOSUL = f"{kosul_tur} AND {kosul_gun}"

# ---------------- Başlık ve özet sayılar ----------------
st.title("İstanbul toplu ulaşımı, Temmuz 2024")
st.write(
    "İstanbulkart verisiyle şehrin ne zaman, hangi hatlarla ve nasıl hareket ettiği. "
    "Tüm hesaplar SQL sorgularıyla yapılmıştır; her grafiğin altında kendi sorgusu yer alır."
)

ozet = sql(f"""
SELECT SUM(number_of_passage) AS yolculuk,
       COUNT(DISTINCT transition_date) AS gun,
       100.0 * SUM(CASE WHEN transfer_type = 'Aktarma' THEN number_of_passage ELSE 0 END)
             / SUM(number_of_passage) AS aktarma
FROM yolculuk WHERE {KOSUL}
""").iloc[0]

k1, k2, k3 = st.columns(3)
k1.metric("Toplam yolculuk", f"{ozet.yolculuk / 1e6:.1f} milyon".replace(".", ","))
k2.metric("Günlük ortalama", f"{ozet.yolculuk / ozet.gun / 1e6:.2f} milyon".replace(".", ","))
k3.metric("Aktarma oranı", f"%{ozet.aktarma:.1f}".replace(".", ","))

sekme_zaman, sekme_hat, sekme_istasyon, sekme_kart = st.tabs(
    ["Zaman", "Hatlar", "İstasyonlar", "Kart türleri"]
)

# ---------------- Zaman ----------------
with sekme_zaman:
    s_gunluk = f"""
SELECT transition_date AS tarih,
       CASE WHEN isodow(transition_date) >= 6 THEN 'Hafta sonu' ELSE 'Hafta içi' END AS gun_tipi,
       SUM(number_of_passage) AS yolculuk
FROM yolculuk
WHERE {KOSUL}
GROUP BY tarih, gun_tipi
ORDER BY tarih"""
    gunluk = sql(s_gunluk)
    fig = px.bar(gunluk, x="tarih", y="yolculuk", color="gun_tipi",
                 labels={"tarih": "", "yolculuk": "Yolculuk", "gun_tipi": ""},
                 title="Günlük yolculuklar")
    st.plotly_chart(fig, use_container_width=True)
    sorguyu_goster(s_gunluk)

    s_saatlik = f"""
SELECT transition_hour AS saat,
       CASE WHEN isodow(transition_date) >= 6 THEN 'Hafta sonu' ELSE 'Hafta içi' END AS gun_tipi,
       SUM(number_of_passage) / COUNT(DISTINCT transition_date) AS ortalama_yolculuk
FROM yolculuk
WHERE {KOSUL}
GROUP BY saat, gun_tipi
ORDER BY gun_tipi, saat"""
    saatlik = sql(s_saatlik)
    fig = px.line(saatlik, x="saat", y="ortalama_yolculuk", color="gun_tipi", markers=True,
                  labels={"saat": "Saat", "ortalama_yolculuk": "Bir günde ortalama yolculuk", "gun_tipi": ""},
                  title="Saat saat ortalama kullanım")
    fig.update_xaxes(dtick=1)
    st.plotly_chart(fig, use_container_width=True)
    sorguyu_goster(s_saatlik)

# ---------------- Hatlar ----------------
with sekme_hat:
    n = st.slider("Gösterilecek hat sayısı", 5, 30, 15)
    s_hat = f"""
SELECT line_name AS hat_kodu,
       any_value(line) AS hat_adi,
       road_type AS tur,
       SUM(number_of_passage) AS yolculuk,
       ROUND(100.0 * SUM(number_of_passage) / SUM(SUM(number_of_passage)) OVER (), 2) AS pay_yuzde
FROM yolculuk
WHERE {KOSUL}
GROUP BY hat_kodu, tur
ORDER BY yolculuk DESC
LIMIT {n}"""
    hatlar = sql(s_hat)
    hatlar["etiket"] = hatlar["hat_kodu"] + " · " + hatlar["hat_adi"]
    hatlar["tur"] = hatlar["tur"].map(TUR_ADI)
    fig = px.bar(hatlar.iloc[::-1], x="yolculuk", y="etiket", color="tur", orientation="h",
                 hover_data={"pay_yuzde": True},
                 labels={"yolculuk": "Yolculuk", "etiket": "", "tur": "", "pay_yuzde": "Toplamdaki pay (%)"},
                 title=f"En yoğun {n} hat", height=max(400, 28 * n))
    fig.update_yaxes(categoryorder="total ascending")
    st.plotly_chart(fig, use_container_width=True)
    sorguyu_goster(s_hat)

    secilen = st.selectbox("Bir hattın gün içindeki kullanımını incele", hatlar["hat_kodu"])
    s_tek = f"""
SELECT transition_hour AS saat,
       CASE WHEN isodow(transition_date) >= 6 THEN 'Hafta sonu' ELSE 'Hafta içi' END AS gun_tipi,
       SUM(number_of_passage) / COUNT(DISTINCT transition_date) AS ortalama_yolculuk
FROM yolculuk
WHERE line_name = '{secilen}' AND {KOSUL}
GROUP BY saat, gun_tipi
ORDER BY gun_tipi, saat"""
    tek = sql(s_tek)
    fig = px.line(tek, x="saat", y="ortalama_yolculuk", color="gun_tipi", markers=True,
                  labels={"saat": "Saat", "ortalama_yolculuk": "Bir günde ortalama yolculuk", "gun_tipi": ""},
                  title=f"{secilen} hattı, saat saat kullanım")
    fig.update_xaxes(dtick=1)
    st.plotly_chart(fig, use_container_width=True)
    sorguyu_goster(s_tek)

# ---------------- İstasyonlar ----------------
with sekme_istasyon:
    st.write(
        "Aynı istasyon veride farklı adlarla kayıtlıdır (örneğin \"USKUDAR 1\", \"USKUDAR-1\", "
        "\"YENIKAPI KUZEY\"). Bu adlar düzenli ifadelerle birleştirilmiştir. Karayolunda durak bilgisi "
        "çoğunlukla yalnızca metrobüs için bulunmaktadır."
    )
    s_ist = f"""
WITH temiz AS (
    SELECT road_type,
           station_poi_desc_cd AS ham_ad,
           regexp_replace(
               regexp_replace(trim(station_poi_desc_cd), '[\\s-]*(KUZEY|GUNEY|BATI|DOGU)$', ''),
               '[\\s-]*[0-9]+$', '') AS istasyon,
           number_of_passage
    FROM yolculuk
    WHERE station_poi_desc_cd IS NOT NULL AND {KOSUL}
)
SELECT istasyon, road_type AS tur,
       SUM(number_of_passage) AS yolculuk,
       string_agg(DISTINCT ham_ad, ' | ') AS birlesen_adlar
FROM temiz
GROUP BY istasyon, tur
ORDER BY yolculuk DESC
LIMIT 20"""
    ist = sql(s_ist)
    ist["etiket"] = ist["istasyon"] + " (" + ist["tur"].map(TUR_ADI) + ")"
    fig = px.bar(ist.iloc[::-1], x="yolculuk", y="etiket", orientation="h",
                 hover_data={"birlesen_adlar": True, "etiket": False},
                 labels={"yolculuk": "Yolculuk", "etiket": "", "birlesen_adlar": "Birleşen adlar"},
                 title="En yoğun 20 istasyon", height=600)
    fig.update_yaxes(categoryorder="total ascending")
    st.plotly_chart(fig, use_container_width=True)
    sorguyu_goster(s_ist)

# ---------------- Kart türleri ----------------
with sekme_kart:
    st.write(
        "Kart türlerinin kime verildiği veri sözlüğünde açıklanmamıştır. Ücretsiz kartların gün ortasında, "
        "İndirimli 1 kartlarının ise gece ve yoğun saatlerde artan payı, sırasıyla 65 yaş üstü ve öğrenci "
        "yolcularla uyumlu bir desendir; ancak bu bir yorumdur."
    )
    s_kart = f"""
WITH t AS (
    SELECT COALESCE(product_kind, 'BILINMIYOR') AS kart,
           transition_hour AS saat,
           SUM(number_of_passage) AS yolculuk
    FROM yolculuk
    WHERE {KOSUL}
    GROUP BY kart, saat
)
SELECT kart, saat, yolculuk,
       ROUND(100.0 * yolculuk / SUM(yolculuk) OVER (PARTITION BY saat), 1) AS saatin_yuzdesi
FROM t
ORDER BY kart, saat"""
    kart = sql(s_kart)
    kart = kart[kart["kart"].isin(["TAM", "INDIRIMLI1", "INDIRIMLI2", "UCRETSIZ"])]
    fig = px.line(kart, x="saat", y="saatin_yuzdesi", color="kart", markers=True,
                  labels={"saat": "Saat", "saatin_yuzdesi": "O saatteki yolculukların yüzdesi", "kart": "Kart türü"},
                  title="Kart türlerinin saatlere göre payı")
    fig.update_xaxes(dtick=1)
    st.plotly_chart(fig, use_container_width=True)
    sorguyu_goster(s_kart)

st.caption("Hazırlayan: Fatma Gülse Kocakaplan · Kod: github.com/FGulseKocakaplan/istanbul-ulasim-sql")
