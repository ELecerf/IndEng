"""Rejouer la courbe du U avec toutes les commandes connues avant la fenêtre maximale."""
import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from dimensionnement import BASE, book, calendar, settings
from run_congestion import simulate
from run_hypotheses import effective_lot_sizes

PLAN = str(BASE / "scenario-dimensionnement.json")


def replicate(seed):
    plan, _ = settings(PLAN)
    cfg, original = book(PLAN, 0.6, "pointe", seed)
    cycle, bounds = calendar(cfg, plan)
    # Translation d'un cycle entier : dispersion et phase de demande conservées.
    jobs = [(arrival, due + cycle, family, times) for arrival, due, family, times in original]
    assert cfg["requestedLead"][0] + cycle > max(cfg["windows"])
    assert all(due-arrival > max(cfg["windows"]) for arrival,due,_,_ in jobs)
    # Mesurer le même groupe de commandes que dans la confirmation antérieure.
    period = [(bounds[0]+cycle, bounds[-1]+cycle)]
    rows = []
    for window in cfg["windows"]:
        progressive = effective_lot_sizes(dict(cfg,sizeFromWindow=dict(coef=.25,max=16,minimumOnly=True)),window)[1]
        for minimum in sorted({1,progressive}):
            m, = simulate(dict(cfg,minLotSize=minimum),jobs,window,cfg["capacity"],16,1,period)
            rows.append((seed,window,minimum,m["n"],m["a_heure"]))
    return rows


if __name__ == "__main__":
    target = BASE / "results/dimensionnement/delais-communs.csv"
    with ProcessPoolExecutor(4) as pool, target.open("w") as stream:
        writer=csv.writer(stream)
        writer.writerow(["graine","fenetre_h","minimum","promis","a_heure"])
        for rows in pool.map(replicate,range(18000,18010)):
            writer.writerows(rows)
