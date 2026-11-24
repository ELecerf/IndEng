"""Plan factoriel apparié : avance individuelle et couverture demandée."""
import math
from concurrent.futures import ProcessPoolExecutor

import pandas as pd
from dimensionnement import BASE, book, calendar, settings
from run_congestion import simulate
from policies import coverage_minimums

PLAN = str(BASE / "scenario-dimensionnement.json")
ADVANCES = [5, 10, 20, 40, 60]
COVERAGES = [5, 10, 15, 20]


def replicate(seed):
    plan, _ = settings(PLAN)
    cfg, original = book(PLAN, .6, "pointe", seed)
    cycle, bounds = calendar(cfg, plan)
    shares = [w / sum(cfg["familyWeights"]) for w in cfg["familyWeights"]]
    p = cfg["bottleneck"]
    hours = sum(share * times[p] for share, times in zip(shares,cfg["processingHours"].values()))
    hours += cfg["setupHours"][p] * (1-sum(s*s for s in shares))
    load = sum(h*r for _,h,r in cfg["phases"])/cycle
    rates = dict(zip(cfg["processingHours"], [s*load/hours for s in shares]))
    rows = []
    for advance in ADVANCES:
        jobs, windows = [], []
        for arrival,due,family,times in original:
            due += cycle
            window = (due-arrival)*advance/100
            windows.append(window)
            jobs.append((due-window,due,family,times))
        for coverage in [0,*COVERAGES]:
            minimums = coverage_minimums(jobs, windows, rates, coverage)
            m, = simulate(dict(cfg,coveragePercent=coverage,orderWindowsHours=windows,familyDemandRates=rates),jobs,math.inf,cfg["capacity"],cfg["size"],1,
                          [(bounds[0]+cycle,bounds[-1]+cycle)])
            cohort=[i for i,j in enumerate(jobs) if bounds[0]+cycle<=j[1]<bounds[-1]+cycle]
            rows.append(dict(graine=seed,avance_pct=advance,couverture_cible_pct=coverage,
                promis=m["n"],a_heure=m["a_heure"],couverture_arrondie_pct=sum(
                    100*minimums[i]/rates[jobs[i][2]]/windows[i] for i in cohort)/len(cohort)))
    return rows


if __name__=="__main__":
    out=BASE/"results/dimensionnement"
    with ProcessPoolExecutor(4) as pool:
        data=pd.DataFrame([r for rows in pool.map(replicate,range(18000,18010)) for r in rows])
    assert data.groupby("graine").promis.nunique().eq(1).all()
    data.to_csv(out/"plan-pourcentages.csv",index=False)
    groups=data.groupby(["avance_pct","couverture_cible_pct"])[["promis","a_heure"]].sum()
    print((100*groups.a_heure/groups.promis).unstack().round(1))
