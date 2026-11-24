"""Plan factoriel apparié : avance individuelle et couverture demandée."""
import math
import numpy as np
from collections import defaultdict
from itertools import product
from functools import partial
from concurrent.futures import ProcessPoolExecutor

import pandas as pd
from dimensionnement import BASE, book, calendar, settings
from run_congestion import simulate
from policies import coverage_minimums

PLAN = str(BASE / "scenario-dimensionnement.json")
ADVANCES = list(range(5, 71, 5))
COVERAGES = [i * 2.5 for i in range(11)]


def replicate(seed, points):
    plan, _ = settings(PLAN)
    cfg, original = book(PLAN, .6, "pointe", seed)
    cycle, bounds = calendar(cfg, plan)
    shares = [w / sum(cfg["familyWeights"]) for w in cfg["familyWeights"]]
    p = cfg["bottleneck"]
    hours = sum(share * times[p] for share, times in zip(shares,cfg["processingHours"].values()))
    hours += cfg["setupHours"][p] * (1-sum(s*s for s in shares))
    load = sum(h*r for _,h,r in cfg["phases"])/cycle
    rates = dict(zip(cfg["processingHours"], [s*load/hours for s in shares]))
    assert all(due > arrival for arrival,due,_,_ in original)
    rows = []
    for advance in sorted({x for x, _ in points}):
        jobs, windows = [], []
        for arrival,due,family,times in original:
            due += 2 * cycle
            window = (due-arrival)*advance/100
            windows.append(window)
            jobs.append((due-window,due,family,times))
        cache = {}
        for coverage in sorted(y for x, y in points if x == advance):
            minimums = coverage_minimums(jobs, windows, rates, coverage)
            signature = tuple(minimums)
            reused = signature in cache
            if not reused:
                trace = defaultdict(list)
                metrics, = simulate(dict(cfg,coveragePercent=coverage,orderWindowsHours=windows,
                                    familyDemandRates=rates, strictMinimum=True,
                                    maxBatchWaitHours=math.inf), jobs, math.inf,
                                    [math.inf]*len(cfg["capacity"]), cfg["size"], 1,
                                    [(bounds[0]+2*cycle,bounds[-1]+2*cycle)], trace)
                measured = [event for event in trace["lot_origins"]
                            if bounds[0]+2*cycle <= event[0] < bounds[-1]+2*cycle
                            and event[2] > 1]
                batching = dict(
                    regroupements_spontanes=sum(event[5] == "spontane" for event in measured),
                    regroupements_apres_attente=sum(event[5] == "apres_attente" for event in measured),
                    attente_volontaire_lots_h=sum(event[4] for event in measured),
                    taille_regroupement_moyenne=(sum(event[2] for event in measured) / len(measured)
                                                if measured else 0))
                for station in range(len(cfg["capacity"])):
                    at_station = [event for event in measured if event[1] == station]
                    suffix = f"_p{station + 1}"
                    batching[f"regroupements_spontanes{suffix}"] = sum(
                        event[5] == "spontane" for event in at_station)
                    batching[f"regroupements_apres_attente{suffix}"] = sum(
                        event[5] == "apres_attente" for event in at_station)
                    batching[f"attente_volontaire_lots_h{suffix}"] = sum(
                        event[4] for event in at_station)
                cache[signature] = metrics, batching
            cohort=[i for i,j in enumerate(jobs) if bounds[0]+2*cycle<=j[1]<bounds[-1]+2*cycle]
            m, batching = cache[signature]
            work_over_window = [100 * sum(jobs[i][3]) / windows[i] for i in cohort]
            rows.append(dict(graine=seed,avance_pct=advance,couverture_cible_pct=coverage,
                reutilise=reused, lot_min=min(minimums[i] for i in cohort),
                lot_max=max(minimums[i] for i in cohort), promis=m["n"],a_heure=m["a_heure"],couverture_arrondie_pct=sum(
                    100*minimums[i]/rates[jobs[i][2]]/windows[i] for i in cohort)/len(cohort),
                w_sur_fenetre_pct=sum(work_over_window)/len(work_over_window),
                w_sur_fenetre_p90_pct=float(np.quantile(work_over_window, .9)),
                **batching))
    return rows



OUT = BASE / "results/dimensionnement"


def campaign(points, seeds, stage):
    with ProcessPoolExecutor(4) as pool:
        rows = pool.map(partial(replicate, points=points), seeds)
        data = pd.DataFrame([row for batch in rows for row in batch])
    assert data.groupby("graine").promis.nunique().eq(1).all()
    data["campagne"] = stage
    return data


def summarize(data):
    rows = []
    for (x,y), g in data.groupby(["avance_pct","couverture_cible_pct"]):
        draws = np.random.default_rng(2026).integers(len(g),size=(5000,len(g)))
        rates = 100*g.a_heure.to_numpy()[draws].sum(axis=1)/g.promis.to_numpy()[draws].sum(axis=1)
        lo,hi = np.quantile(rates,[.025,.975])
        row = dict(avance=x,couverture=y,otd=100*g.a_heure.sum()/g.promis.sum(),
                   bas=lo,haut=hi,lot_min=g.lot_min.min(),lot_max=g.lot_max.max())
        for name in ("w_sur_fenetre_pct", "w_sur_fenetre_p90_pct"):
            if name in g:
                row[name] = g[name].mean()
        for name in [column for column in data.columns if column.startswith((
                "regroupements_spontanes", "regroupements_apres_attente",
                "attente_volontaire_lots_h", "taille_regroupement_moyenne"))]:
            row[name] = g[name].mean()
        rows.append(row)
    return pd.DataFrame(rows)


def refine(summary):
    rate = {(r.avance,r.couverture):r.otd for r in summary.itertuples()}
    extra = set()
    for x,y in rate:
        for dx,dy in [(5,0),(0,2.5)]:
            neighbor = x+dx,y+dy
            if neighbor in rate and (abs(rate[x,y]-rate[neighbor])>=5 or
                                   min(rate[x,y],rate[neighbor])<95<=max(rate[x,y],rate[neighbor])):
                extra.update([(x,y),neighbor,(x+dx/2,y+dy/2)])
    extra.update(product([40,45,50,55,60],[10,12.5,15,20]))
    extra.update((x,0) for x,_ in list(extra))
    return extra


def complete_decision(exploration, confirmation):
    estimates = summarize(confirmation)
    coarse = summarize(exploration)
    covered = set(estimates.query("couverture > 0 and bas >= 95").avance)
    tested = set(zip(estimates.avance, estimates.couverture))
    extra = set()
    for x in set(estimates.avance) | set(coarse.avance):
        if x in covered:
            continue
        choices = coarse.query("avance == @x and couverture > 0 and bas >= 95")
        available = [y for y in choices.couverture if (x,y) not in tested]
        for y in [0, max(available, default=10)]:
            if (x,y) not in tested:
                extra.add((x,y))
    if extra:
        additional = campaign(extra,range(19000,19020),"confirmation")
        confirmation = pd.concat([confirmation,additional],ignore_index=True)
    return confirmation


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--full-range", action="store_true")
    args = parser.parse_args()
    if args.full_range:
        points = set(product(range(10,101,10),range(10,101,10)))
        points.update((x,0) for x in range(10,101,10))
        data = campaign(points,range(19000,19020),"confirmation")
        data.to_csv(OUT/"carte-10-100-repetitions.csv",index=False)
        summarize(data).to_csv(OUT/"carte-10-100-synthese.csv",index=False)
        raise SystemExit

    exploration = campaign(set(product(ADVANCES,COVERAGES)),range(18000,18010),"exploration")
    exploration.to_csv(OUT/"carte-otd-exploration.csv",index=False)
    confirmation = campaign(refine(summarize(exploration)),range(19000,19020),"confirmation")
    confirmation = complete_decision(exploration, confirmation)
    pd.concat([exploration,confirmation]).to_csv(OUT/"carte-otd-repetitions.csv",index=False)
    print(len(exploration),len(confirmation))
