# Analisis jejak penggunaan air infrastruktur AI dengan Teori Graf
# Library: pandas, networkx, matplotlib
# Cara menjalankan: letakkan nodes.csv, edges.csv, parameter_simulasi.csv
# dan file ini dalam satu folder, lalu jalankan: python analisis_graf.py

import pandas as pd
import networkx as nx
import matplotlib
matplotlib.use("Agg")  # supaya gambar bisa disimpan tanpa membuka jendela
import matplotlib.pyplot as plt

# ---------------------------------------------------------------
# 1. Membaca data dan membangun graf berarah (DiGraph)
# ---------------------------------------------------------------
nodes = pd.read_csv("nodes.csv")
edges = pd.read_csv("edges.csv")

G = nx.DiGraph()
for _, r in nodes.iterrows():
    G.add_node(r["kode"], nama=r["nama"], kelompok=r["kelompok"])

for _, r in edges.iterrows():
    if pd.notna(r["bobot_L_per_kWh"]):
        # sisi yang punya data diberi bobot (satuan L/kWh)
        G.add_edge(r["sumber"], r["tujuan"], weight=float(r["bobot_L_per_kWh"]))
    else:
        # sisi tanpa data hanya struktural, tidak diberi bobot
        G.add_edge(r["sumber"], r["tujuan"])

# ---------------------------------------------------------------
# 2. Memeriksa sifat graf
# ---------------------------------------------------------------
print("Jumlah simpul :", G.number_of_nodes())
print("Jumlah sisi   :", G.number_of_edges())
print("Asiklik (DAG) :", nx.is_directed_acyclic_graph(G))
print("Terhubung lemah:", nx.is_weakly_connected(G))

# ---------------------------------------------------------------
# 3. Degree, weighted degree, dan betweenness
# ---------------------------------------------------------------
betweenness = nx.betweenness_centrality(G, normalized=False)  # nilai mentah

def jumlah_bobot(kode, arah):
    """Menjumlahkan bobot sisi masuk ('in') atau keluar ('out').
    Mengembalikan None bila tidak ada sisi berbobot."""
    if arah == "in":
        data = G.in_edges(kode, data="weight")
    else:
        data = G.out_edges(kode, data="weight")
    bobot = [w for _, _, w in data if w is not None]
    return sum(bobot) if bobot else None

baris = []
for kode in G.nodes:
    baris.append({
        "kode": kode,
        "simpul": G.nodes[kode]["nama"],
        "in_degree": G.in_degree(kode),
        "out_degree": G.out_degree(kode),
        "total_degree": G.degree(kode),
        "betweenness": betweenness[kode],
        "w_in": jumlah_bobot(kode, "in"),
        "w_out": jumlah_bobot(kode, "out"),
    })
hasil = pd.DataFrame(baris)
hasil.to_csv("hasil_node.csv", index=False)
print("\nTabel simpul:")
print(hasil.to_string(index=False))
# jumlah total degree harus 2 x jumlah sisi (cek)
print("\nJumlah total degree =", hasil["total_degree"].sum(),
      "= 2 x", G.number_of_edges())

# ---------------------------------------------------------------
# 4. Matriks ketetanggaan (baris = asal, kolom = tujuan)
# ---------------------------------------------------------------
urutan = list(nodes["kode"])
adj = nx.to_pandas_adjacency(G, nodelist=urutan, weight=None, dtype=int)
adj.to_csv("adjacency_matrix.csv")
print("Jumlah angka 1 pada matriks =", int(adj.values.sum()))

# ---------------------------------------------------------------
# 5. Analisis jalur dari N1 (N9 = air langsung, N10 = air tidak langsung,
#    N18 = dampak pada ketersediaan air bersih)
# ---------------------------------------------------------------
print("\nAnalisis jalur dari N1:")
for tujuan in ["N9", "N10", "N18"]:
    for jalur in nx.all_simple_paths(G, "N1", tujuan):
        total, ada_bobot = 0.0, False
        for a, b in zip(jalur[:-1], jalur[1:]):
            w = G[a][b].get("weight")
            if w is not None:
                total += w
                ada_bobot = True
        teks_bobot = f"{total:.2f}" if ada_bobot else "tidak ada data"
        print(f"  ke {tujuan}: {' -> '.join(jalur)} | {len(jalur)-1} sisi | bobot {teks_bobot}")

# ---------------------------------------------------------------
# 6. Simulasi air total = WUE + EWIF x PUE   (satuan L per kWh beban IT)
# ---------------------------------------------------------------
p = pd.read_csv("parameter_simulasi.csv").set_index("parameter")["nilai"]
teknologi = {
    "Evaporative":    (p["wue_evaporative"],    p["faktor_pue_evaporative"]),
    "Dry cooling":    (p["wue_dry"],            p["faktor_pue_dry"]),
    "Direct-to-chip": (p["wue_direct_to_chip"], p["faktor_pue_direct_to_chip"]),
}
rows = []
for nama, (wue, faktor) in teknologi.items():
    pue = p["pue_dasar"] * faktor
    rows.append({
        "teknologi": nama,
        "wue": wue,
        "pue": round(pue, 4),
        "total_listrik_rata_rata_AS": round(wue + p["ewif_rata_as"] * pue, 2),
        "total_jaringan_hemat_air": round(wue + p["ewif_hemat_air"] * pue, 2),
    })
sim = pd.DataFrame(rows)
sim.to_csv("simulasi_teknologi.csv", index=False)
print("\nSimulasi total air (L per kWh beban IT):")
print(sim.to_string(index=False))

# Titik impas dry cooling vs evaporative:
# wue_evap + E x pue_evap = wue_dry + E x pue_dry  ->  E = selisih WUE / selisih PUE
pue_evap = p["pue_dasar"] * p["faktor_pue_evaporative"]
pue_dry = p["pue_dasar"] * p["faktor_pue_dry"]
impas = (p["wue_evaporative"] - p["wue_dry"]) / (pue_dry - pue_evap)
print(f"Titik impas dry vs evaporative: EWIF = {impas:.2f} L/kWh")

# ---------------------------------------------------------------
# 7. Menggambar graf (graf.png) - tampilan bertema teknologi
# ---------------------------------------------------------------
import textwrap
from matplotlib.patches import FancyArrowPatch, Rectangle

# Posisi tiap simpul (x, y) ditentukan manual supaya alurnya rapi kiri ke kanan
pos = {
    "N1": (0, 0), "N2": (1.5, 0), "N3": (3, 0), "N4": (4.5, 0), "N5": (6, 0),
    "N6": (7.8, 1.3),                                   # sistem pendinginan
    "N11": (9.8, 4.0), "N12": (9.8, 2.7), "N13": (9.8, 1.4),
    "N14": (9.8, 0.1), "N15": (9.8, -1.2),              # lima teknologi
    "N16": (12.0, 1.4), "N9": (14.0, 1.4),              # pembuangan panas, air
    "N7": (7.8, -4.0), "N8": (9.8, -4.0), "N10": (14.0, -4.0),  # jalur listrik
    "N17": (16.3, -0.8), "N18": (18.3, -0.8),           # dampak
}

# Warna bertema teknologi (neon di atas latar gelap)
BG = "#0B1020"
warna = {
    "umum": "#8FA3BF",
    "langsung": "#00E5FF",
    "tidak_langsung": "#FFAB40",
    "dampak": "#FF4D6D",
}

fig, ax = plt.subplots(figsize=(20, 9.5))
fig.patch.set_facecolor(BG)
ax.set_facecolor(BG)
ax.set_xlim(-1.2, 19.6)
ax.set_ylim(-5.9, 6.3)
ax.axis("off")

# Pita latar untuk membedakan area (jalur langsung, tidak langsung, dampak)
def pita(x0, y0, x1, y1, warna_pita, judul):
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor=warna_pita,
                           alpha=0.07, edgecolor=warna_pita, linewidth=1,
                           linestyle="--"))
    ax.text(x0 + 0.2, y1 - 0.25, judul, color=warna_pita, fontsize=10,
            fontweight="bold", va="top", alpha=0.9)

pita(7.0, -2.4, 15.0, 5.3, warna["langsung"], "JALUR AIR LANGSUNG  (pendinginan)")
pita(7.0, -5.4, 15.0, -2.8, warna["tidak_langsung"], "JALUR AIR TIDAK LANGSUNG  (listrik)")
pita(15.4, -2.5, 19.2, 0.9, warna["dampak"], "DAMPAK KE AIR BERSIH")
pita(-0.7, -1.0, 6.7, 1.0, warna["umum"], "ALUR PENGGUNA DAN KOMPUTASI")

# Menggambar sisi (panah). Warna sisi mengikuti kelompok simpul asal.
for a, b in G.edges:
    w = G[a][b].get("weight")
    panah = FancyArrowPatch(pos[a], pos[b], arrowstyle="-|>", mutation_scale=16,
                            color=warna[G.nodes[a]["kelompok"]], linewidth=1.8,
                            alpha=0.85, shrinkA=22, shrinkB=22, zorder=2)
    ax.add_patch(panah)
    if w is not None:  # sisi berbobot diberi label angka
        tx = (pos[a][0] + pos[b][0]) / 2
        ty = (pos[a][1] + pos[b][1]) / 2
        ax.text(tx, ty + 0.18, f"{w:.2f} L/kWh", color="white", fontsize=8.5,
                ha="center", va="bottom", zorder=5,
                bbox=dict(boxstyle="round,pad=0.25", facecolor=BG,
                          edgecolor=warna[G.nodes[a]["kelompok"]], linewidth=1))

# Menggambar simpul dengan efek cahaya (glow): lingkaran bertumpuk, makin besar makin pudar
for n in G.nodes:
    x, y = pos[n]
    c = warna[G.nodes[n]["kelompok"]]
    for ukuran, alfa in [(2600, 0.05), (1900, 0.09), (1300, 0.15)]:
        ax.scatter(x, y, s=ukuran, color=c, alpha=alfa, zorder=3)
    ax.scatter(x, y, s=850, facecolor=BG, edgecolor=c, linewidth=2.4, zorder=4)
    ax.text(x, y, n, color="white", fontsize=10, fontweight="bold",
            ha="center", va="center", zorder=6)
    # nama simpul di bawah lingkaran (dipotong per baris agar tidak terlalu lebar)
    lebar = 30 if n in ["N11", "N12", "N13", "N14", "N15"] else 16  # teknologi cukup satu baris
    nama = "\n".join(textwrap.wrap(G.nodes[n]["nama"], lebar))
    ax.text(x, y - 0.5, nama, color=c, fontsize=8, ha="center", va="top", zorder=6)

# Judul
ax.text(-1.0, 6.15, "GRAF JEJAK AIR INFRASTRUKTUR AI", color="white",
        fontsize=20, fontweight="bold", va="top")
ax.text(-1.0, 5.55, "Dari prompt pengguna hingga tekanan pada ketersediaan air bersih",
        color="#8FA3BF", fontsize=11, va="top")

# Keterangan di bagian bawah
ax.text(19.5, -5.8,
        f"{G.number_of_nodes()} simpul  |  {G.number_of_edges()} sisi  |  "
        "panah = arah alur pengaruh  |  angka pada sisi = bobot (L/kWh)",
        color="#8FA3BF", fontsize=9, ha="right", va="bottom")

plt.savefig("graf.png", dpi=150, facecolor=BG, bbox_inches="tight")
print("\nGambar graf disimpan ke graf.png")

# ---------------------------------------------------------------
# 8. Grafik titik impas (grafik_titik_impas.png)
#    Sumbu x: EWIF (air tidak langsung per kWh listrik)
#    Sumbu y: total air per kWh beban IT = WUE + EWIF x PUE
# ---------------------------------------------------------------
import numpy as np

def koma(angka, desimal=2):
    """Menulis angka dengan koma desimal, contoh 7.1 -> 7,10"""
    return f"{angka:.{desimal}f}".replace(".", ",")

ewif = np.linspace(0, 12, 200)
garis = {
    "Evaporative":    (p["wue_evaporative"],    p["pue_dasar"] * p["faktor_pue_evaporative"],    "#FFAB40"),
    "Dry cooling":    (p["wue_dry"],            p["pue_dasar"] * p["faktor_pue_dry"],            "#00E5FF"),
    "Direct-to-chip": (p["wue_direct_to_chip"], p["pue_dasar"] * p["faktor_pue_direct_to_chip"], "#7CFFB2"),
}

fig, ax = plt.subplots(figsize=(11, 6.5))
fig.patch.set_facecolor(BG)
ax.set_facecolor(BG)

for nama, (wue, pue, c) in garis.items():
    ax.plot(ewif, wue + ewif * pue, color=c, linewidth=2.8, label=nama)

# Dua skenario listrik sebagai garis tegak putus-putus
for nilai, teks in [(p["ewif_hemat_air"], "Jaringan hemat air"),
                    (p["ewif_rata_as"], "Rata-rata AS")]:
    ax.axvline(nilai, color="#8FA3BF", linestyle="--", linewidth=1)
    ax.text(nilai + 0.1, 0.3, f"{teks}\n({koma(nilai)} L/kWh)", color="#8FA3BF",
            fontsize=9, va="bottom")

# Titik impas: evaporative dan dry cooling berpotongan
y_impas = p["wue_evaporative"] + impas * pue_evap
for ukuran, alfa in [(1400, 0.08), (800, 0.15), (400, 0.25)]:
    ax.scatter(impas, y_impas, s=ukuran, color="#FF4D6D", alpha=alfa, zorder=3)
ax.scatter(impas, y_impas, s=90, color="#FF4D6D", edgecolor="white", zorder=4)
ax.annotate(f"Titik impas\nEWIF = {koma(impas)} L/kWh",
            xy=(impas, y_impas), xytext=(impas - 4.6, y_impas + 2.2),
            color="white", fontsize=11, fontweight="bold",
            arrowprops=dict(arrowstyle="-|>", color="#FF4D6D", linewidth=1.5))
ax.text(impas + 0.25, 4.2,
        "Di kanan titik ini, dry cooling\nmalah lebih boros air total\ndaripada evaporative",
        color="#FF4D6D", fontsize=9.5, va="top")

ax.set_xlim(0, 12)
ax.set_ylim(0, 17)
ax.set_xlabel("EWIF: air tidak langsung per kWh listrik (L/kWh)", color="#8FA3BF")
ax.set_ylabel("Total air per kWh beban IT (L/kWh)", color="#8FA3BF")
ax.tick_params(colors="#8FA3BF")
for sisi in ax.spines.values():
    sisi.set_color("#2A3350")
ax.grid(color="#1B2540", linewidth=0.8)
ax.legend(loc="upper left", facecolor=BG, edgecolor="#2A3350", labelcolor="white")
ax.set_title("Titik impas teknologi pendinginan: seberapa bersih listriknya?",
             color="white", fontsize=15, fontweight="bold", loc="left", pad=14)
plt.tight_layout()
plt.savefig("grafik_titik_impas.png", dpi=150, facecolor=BG)
print("Grafik titik impas disimpan ke grafik_titik_impas.png")
