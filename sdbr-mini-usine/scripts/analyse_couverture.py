"""Relie la couverture du lot à la perte de service sur les mêmes carnets."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

out = Path(__file__).resolve().parents[1] / "results/dimensionnement"
source = out / "exploration"
keys = ["profil", "cv", "fenetre", "minimum", "graine", "phase"]
measures = pd.read_csv(source / "mesures.csv")
coverage = pd.read_csv(source / "couverture-demande.csv")
work = json.loads((source / "configuration.json").read_text())["usine"]["workContentHours"]
coverage["fenetre"] = (coverage.fenetre_h / work).round(6)
ratios = coverage.groupby(keys).couverture_sur_fenetre.median().rename("ratio")
data = measures.merge(ratios, on=keys, validate="one_to_one")
pairs = [k for k in keys if k != "minimum"]
ref = data[data.minimum == 1][pairs + ["n", "a_heure"]]
data = data.merge(ref, on=pairs, suffixes=("", "_ref"), validate="many_to_one")
assert data.n.eq(data.n_ref).all()
data["perdus"] = data.a_heure_ref - data.a_heure
group = ["profil", "cv", "fenetre", "minimum", "phase"]
summary = data.groupby(group).agg(ratio=("ratio","median"), n=("n","sum"),
                                 a_heure=("a_heure","sum"), perdus=("perdus","sum")).reset_index()
summary["otd"] = 100 * summary.a_heure / summary.n
summary["perte_points"] = 100 * summary.perdus / summary.n
summary.to_csv(out / "couverture-pertes.csv", index=False)
fig, axes = plt.subplots(1, 3, figsize=(12, 4), sharey=True, layout="constrained")
for cv, ax in zip(sorted(summary.cv.unique()), axes):
    points = summary[(summary.cv == cv) & (summary.phase == "global") & (summary.minimum > 1)]
    for (profile, w), g in points.groupby(["profil", "fenetre"]):
        ax.plot(100*g.ratio, g.perte_points, "o-" if profile=="pointe" else "x--",
                label=f"{w*work:.0f} h · {profile}")
    ax.set(title=f"Variabilité {cv:g}", xlabel="Couverture / fenêtre (%)")
    ax.axhline(5, color="gray", lw=.8)
    ax.grid(alpha=.2)
axes[0].set_ylabel("Perte de livraisons à l’heure (points)")
axes[-1].legend(fontsize=7)
fig.savefig(out / "couverture-pertes.png", dpi=160)
print(summary.query("profil=='pointe' and cv==0.6 and phase=='global'")[["fenetre","minimum","ratio","otd","perte_points"]].round(2).to_string(index=False))
print(summary.query("profil=='pointe' and cv==0.6 and fenetre==8 and minimum in [2,4,6]")[["minimum","phase","ratio","otd","perte_points"]].round(2).to_string(index=False))
