"""Produire les vues et la table de décision du plan factoriel affiné."""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from carte_otd import OUT, summarize

data = pd.read_csv(OUT / "carte-10-100-repetitions.csv")
exploration = summarize(data)
confirmation = summarize(data[data.campagne == "confirmation"])
confirmed = confirmation.assign(statut=confirmation.apply(
    lambda r: "Objectif confirmé" if r.bas >= 95 else "Sous 95 %" if r.haut < 95 else "Incertain", axis=1))
ref = confirmed[confirmed.couverture == 0].set_index("avance").otd
confirmed["ecart_temoin"] = confirmed.otd - confirmed.avance.map(ref)
confirmed.to_csv(OUT/"carte-10-100-confirmation.csv",index=False)

decision = []
for x in sorted(set(exploration.avance) | set(confirmed.avance)):
    candidates = confirmed[(confirmed.avance == x) & (confirmed.couverture > 0)]
    good = candidates[candidates.bas >= 95]
    row = {"avance_pct":x, "couvertures_verifiees":len(candidates),
           "couvertures_incertaines_pct":", ".join(map(str,candidates[candidates.statut=="Incertain"].couverture)), "couvertures_confirmees_pct":", ".join(map(str,good.couverture)),
           "couvertures_sous_objectif_pct":", ".join(map(str,candidates[candidates.haut<95].couverture))}
    if not good.empty:
        best = good.iloc[-1]
        row.update(couverture_max_pct=best.couverture,otd=best.otd,lot_min=best.lot_min,
                   lot_max=best.lot_max,ecart_temoin=best.ecart_temoin)
    decision.append(row)
pd.DataFrame(decision).to_csv(OUT/"carte-10-100-decision.csv",index=False)

surface = exploration[exploration.couverture > 0].pivot(index="couverture",columns="avance",values="otd")
fig = make_subplots(rows=1,cols=3,specs=[[{"type":"scene"},{"type":"xy"},{"type":"xy"}]],
                    column_widths=[.42,.28,.30],
                    subplot_titles=("Relief de l’OTD", "Réglages vus du dessus",
                                    "OTD selon la part de fenêtre consommée par le travail"))
fig.add_trace(go.Surface(x=surface.columns,y=surface.index,z=surface.values,colorscale="Viridis",
                         colorbar=dict(title="OTD (%)",x=.44),opacity=.8,name="Grille 10–100 %"),1,1)
fig.add_trace(go.Surface(x=[10,100],y=[10,100],z=[[95,95],[95,95]],showscale=False,opacity=.22,
                         colorscale=[[0,"#bf5736"],[1,"#bf5736"]],name="Objectif de 95 %",hoverinfo="skip"),1,1)
def details(frame):
    if "regroupements_spontanes" not in frame:
        return frame.otd.map(lambda v:f"Campagne : {v:.1f} % à l’heure")
    total = frame.regroupements_spontanes + frame.regroupements_apres_attente
    spontaneous_share = 100 * frame.regroupements_spontanes / total.where(total > 0, 1)
    return pd.Series([
        (f"Campagne : {row.otd:.1f} % à l’heure"
         f"<br>Regroupements spontanés : {row.regroupements_spontanes:.1f} ({share:.0f} %)"
         f"<br>Regroupements après attente : {row.regroupements_apres_attente:.1f}"
         f"<br>Attente volontaire cumulée : {row.attente_volontaire_lots_h:.1f} h")
        for row, share in zip(frame.itertuples(), spontaneous_share)], index=frame.index)


hover="Avance %{x}%<br>Couverture %{y}%<br>%{text}<extra></extra>"
fig.add_trace(go.Scatter3d(x=exploration.avance,y=exploration.couverture,z=exploration.otd,
                          mode="markers",marker=dict(size=2,color="#182833"),
                          text=details(exploration),
                          hovertemplate=hover,name="Campagne"),1,1)
fig.add_trace(go.Scatter(x=exploration.avance,y=exploration.couverture,mode="markers",
                         marker=dict(color="#b8bec5",size=5),showlegend=False,
                         text=details(exploration),
                         hovertemplate=hover),1,2)
for state,color in [("Objectif confirmé","#23845d"),("Sous 95 %","#ad3b36"),("Incertain","#bd8411")]:
    g=confirmed[confirmed.statut==state]
    labels=[f"{r.otd:.1f} % à l’heure [{r.bas:.1f}–{r.haut:.1f}]<br>Minimum de {r.lot_min} à {r.lot_max} OF" for r in g.itertuples()]
    fig.add_trace(go.Scatter3d(x=g.avance,y=g.couverture,z=g.otd,mode="markers",
                              marker=dict(size=3,color=color),text=labels,hovertemplate=hover,
                              showlegend=False),1,1)
    fig.add_trace(go.Scatter(x=g.avance,y=g.couverture,mode="markers",
                            marker=dict(size=7,color=color),text=labels,hovertemplate=hover,name=state),1,2)
if "w_sur_fenetre_pct" in exploration:
    for coverage, group in exploration.groupby("couverture"):
        group = group.sort_values("w_sur_fenetre_pct")
        fig.add_trace(go.Scatter(
            x=group.w_sur_fenetre_pct, y=group.otd, mode="lines+markers",
            marker=dict(size=5), line=dict(width=1.5),
            name=f"Regroupement {coverage:g} %", legendgroup=f"coverage-{coverage:g}",
            text=details(group),
            hovertemplate="W/F moyen %{x:.2f} %<br>OTD %{y:.1f} %<br>%{text}<extra></extra>"), 1, 3)
fig.update_layout(title="Livraisons à l’heure selon l’avance au lancement et la couverture du lot<br><sup>100 % en bas · plan orange à 95 % · surface entre les points d’exploration</sup>",
                  template="plotly_white",height=660,width=1500,scene=dict(xaxis_title="Avance (% du délai client)",
                  yaxis=dict(title="Couverture (% de la fenêtre)",range=[10,100]),xaxis=dict(range=[10,100]),zaxis=dict(title="OTD (%)",range=[100,0])),
                  legend=dict(orientation="h",y=-.17))
fig.update_xaxes(title_text="Avance (% du délai client)",row=1,col=2)
fig.update_yaxes(title_text="Couverture (% de la fenêtre)",range=[10,100],row=1,col=2)
fig.update_xaxes(title_text="W/F moyen (%)",type="log",autorange="reversed",row=1,col=3)
fig.update_yaxes(title_text="OTD (%)",range=[100,0],row=1,col=3)
fig.write_html(OUT/"carte-10-100.html",include_plotlyjs=True)
# Le lien principal ouvre toujours la carte complète courante.
(OUT/"carte-otd.html").write_bytes((OUT/"carte-10-100.html").read_bytes())

# Vue dédiée : W/F doit être un axe principal, pas une information secondaire.
if "w_sur_fenetre_pct" in exploration:
    wf = exploration.pivot(index="couverture", columns="avance", values="w_sur_fenetre_pct")
    z = exploration.pivot(index="couverture", columns="avance", values="otd")
    # W/F ne dépend pratiquement pas de la couverture ; la moyenne évite de laisser
    # les minuscules écarts Monte-Carlo déformer l'axe commun de la carte.
    x_wf = wf.mean(axis=0).to_numpy()
    dedicated = make_subplots(rows=1, cols=2,
        subplot_titles=("Carte de l’OTD", "Courbes par niveau de regroupement"),
        column_widths=[.48, .52])
    dedicated.add_trace(go.Heatmap(
        x=x_wf, y=z.index, z=z.to_numpy(), colorscale="Viridis_r",
        zmin=0, zmax=100, colorbar=dict(title="OTD (%)", x=.46),
        hovertemplate="W/F moyen %{x:.2f} %<br>Regroupement %{y:g} %<br>OTD %{z:.1f} %<extra></extra>"), 1, 1)
    for coverage, group in exploration.groupby("couverture"):
        group = group.sort_values("w_sur_fenetre_pct", ascending=False)
        dedicated.add_trace(go.Scatter(
            x=group.w_sur_fenetre_pct, y=group.otd, mode="lines+markers",
            name=f"Regroupement {coverage:g} %", marker=dict(size=6),
            text=details(group),
            hovertemplate="W/F moyen %{x:.2f} %<br>OTD %{y:.1f} %<br>%{text}<extra></extra>"), 1, 2)
    dedicated.update_layout(
        title=("OTD en fonction de W/F et du regroupement"
               "<br><sup>W = somme des temps opératoires d’un OF · F = fenêtre de lancement</sup>"),
        template="plotly_white", height=720, width=1450,
        legend=dict(orientation="h", y=-.19))
    dedicated.update_xaxes(title_text="W/F moyen (%) — davantage de marge vers la droite",
                           type="log", autorange="reversed", row=1, col=1)
    dedicated.update_yaxes(title_text="Regroupement (% de la fenêtre)", row=1, col=1)
    dedicated.update_xaxes(title_text="W/F moyen (%) — davantage de marge vers la droite",
                           type="log", autorange="reversed", row=1, col=2)
    dedicated.update_yaxes(title_text="OTD (%)", range=[0, 100], row=1, col=2)
    dedicated.write_html(OUT/"carte-otd-w-sur-fenetre.html", include_plotlyjs=True)

pdf, (ax, top) = plt.subplots(1,2,figsize=(12,5),subplot_kw={},layout="constrained")
ax.remove()
ax=pdf.add_subplot(121,projection="3d")
import numpy as np
x,y=np.meshgrid(surface.columns,surface.index)
ax.plot_surface(x,y,surface.values,cmap="viridis",alpha=.82)
ax.scatter(exploration.avance,exploration.couverture,exploration.otd,s=4,color="#162d37")
ax.plot_surface(np.array([[10,100],[10,100]]),np.array([[10,10],[100,100]]),np.full((2,2),95),color="#bf5736",alpha=.25)
ax.set(xlabel="Avance (%)",ylabel="Couverture (%)",zlabel="OTD (%)",zlim=(100,0))
top.scatter(exploration.avance,exploration.couverture,s=8,color="#b8bec5",label="Campagne seule")
for state,color in [("Objectif confirmé","#23845d"),("Sous 95 %","#ad3b36"),("Incertain","#bd8411")]:
    g=confirmed[confirmed.statut==state]
    top.scatter(g.avance,g.couverture,s=16,color=color,label=state)
top.set(xlabel="Avance (% du délai client)",ylabel="Couverture (% de la fenêtre)",title="Objectif de 95 %")
top.legend(fontsize=8)
top.grid(alpha=.2)
pdf.savefig(OUT/"carte-10-100.pdf")
