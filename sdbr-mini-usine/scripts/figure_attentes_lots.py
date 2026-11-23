"""Comparer attente au goulot, attente de traversée et respect des dates."""
from pathlib import Path
from zipfile import ZipFile

import matplotlib.pyplot as plt
import pandas as pd

base = Path(__file__).resolve().parents[1] / "results"
out = base / "dimensionnement"
s = pd.read_csv(out / "exploration/synthese.csv").query(
    "phase=='global' and cv==0.6 and profil=='pointe' and fenetre==8").copy()
with ZipFile(out / "exploration/commandes.zip") as archive:
    for i, row in s.iterrows():
        prefix = f"pointe-0.6-8-{int(row.minimum)}-0-"
        jobs = pd.concat([pd.read_csv(archive.open(n), compression="gzip")
                          for n in archive.namelist() if n.startswith(prefix)])
        s.loc[i,"attente_of"] = (jobs.livraison-jobs.lancement-jobs.travail-jobs.reglages_of).mean()

ref = pd.read_csv(base / "lot-fenetre-coef/replications.csv").query("phase=='global'")
fig, axes = plt.subplots(1,3,figsize=(14,4.5), layout="constrained")
for key,label in [("attente","Attente de constitution"),("reglages","Réglages")]:
    axes[0].plot(s.minimum,s[key],"o-",label=label)
axes[0].set(title="Temps du goulot",ylabel="Heures par cycle de 2 400 h")
axes[1].plot(s.minimum,s.attente_of,"o-",color="#a23d23")
axes[1].set(title="Attente subie par un ordre",ylabel="Heures moyennes sur les dix postes")
for ax in axes[:2]:
    ax.set(xlabel="Minimum exigé par famille (OF)",xticks=s.minimum)
for key,label in [("temoin","Minimum de 1"),("k025","Minimum croissant")]:
    g=ref[ref.variante==key].groupby("fenetre").otd.mean()
    axes[2].plot(g.index,g,"o-",ms=3,label=label)
axes[2].set(title="Lecture du U de Goldratt",xlabel="Avance au lancement (h)",ylabel="Livraisons à l’heure (%)",ylim=(103,-3))
for ax in axes:
    ax.grid(alpha=.2)
for ax in (axes[0],axes[2]):
    ax.legend(fontsize=9)
fig.suptitle("À gauche et au centre : avance fixe de 435 h, variabilité moyenne, avec pointe.   À droite : campagne d’origine.",fontsize=12)
fig.savefig(out/"attentes-lots.png",dpi=170)
print(s[["minimum","attente_of"]].round(1).to_string(index=False))
