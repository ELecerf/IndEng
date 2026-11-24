"""Comparer les règles sur les mêmes commandes, fenêtres courtes comprises."""
from collections import defaultdict
from statistics import mean

import plotly.graph_objects as go
from carte_otd import PLAN, OUT, book, calendar, replicate, settings, simulate

points = [.5, 1, 2, 5, 10, 30, 60, 100]
samples = defaultdict(list)
for seed in range(19000, 19003):
    cfg, orders = book(PLAN, .6, "pointe", seed)
    cycle, bounds = calendar(cfg, settings(PLAN)[0])
    period = [(bounds[0]+2*cycle, bounds[-1]+2*cycle)]
    rows = replicate(seed, {(x, c) for x in points for c in (0, 30, 50)})
    for row in rows:
        coverage = row["couverture_cible_pct"]
        label = f"Minimum de lot couvrant {coverage} % de F" if coverage else "Regroupements spontanés"
        samples[label, row["avance_pct"]].append((row["w_sur_fenetre_pct"], row["a_heure"], row["promis"]))
    for x in points:
        jobs = []
        for arrival, due, family, times in orders:
            due += 2*cycle
            jobs.append((due-(due-arrival)*x/100, due, family, times))
        result, = simulate(dict(cfg, dispatchRule="fifo", minLotSize=1), jobs, float("inf"),
                           [float("inf")]*len(cfg["capacity"]), 1, 1, period)
        ratio = samples["Regroupements spontanés", x][-1][0]
        samples["Sans regroupement (FIFO unitaire)", x].append((ratio, result["a_heure"], result["n"]))

fig = go.Figure()
for label in dict.fromkeys(label for label, x in samples):
    ratios, late = [], []
    for x in points:
        values = samples[label, x]
        ratios.append(mean(v[0] for v in values))
        late.append(100*(1-sum(v[1] for v in values)/sum(v[2] for v in values)))
    print(label, [round(v,1) for v in late])
    fig.add_scatter(x=ratios, y=late, name=label, mode="lines+markers",
                    hovertemplate="W/F %{x:.2f} % · retards %{y:.1f} %<extra>%{fullData.name}</extra>")
fig.update_layout(title="Commandes en retard selon la fenêtre de lancement · 3 répétitions appariées",
                  template="plotly_white", legend=dict(orientation="h", y=-.25),
                  xaxis=dict(title="W/F moyen (%) · fenêtre croissante vers la droite",
                             type="log", autorange="reversed"),
                  yaxis=dict(title="Commandes en retard (100 % − OTD)", range=[-2,102]))
fig.write_html(OUT/"carte-u-comparee.html")
