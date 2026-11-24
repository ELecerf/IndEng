"""Campagne de dimensionnement des lots. Depuis sdbr-mini-usine : python scripts/dimensionnement.py exploration."""
import argparse
import csv
import gzip
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import product
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256

import numpy as np

from demand import orders
from line_config import resolve_line
from run_congestion import simulate

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "results/dimensionnement"


@lru_cache
def settings(path):
    plan = json.loads(Path(path).read_text())
    base = json.loads((BASE / plan["source"]).read_text())
    base.pop("variants")
    return plan, resolve_line(base)


def calendar(cfg, plan):
    cycle = sum(h for _, h, _ in cfg["phases"])
    start = plan["warmupCycles"] * cycle
    bounds = [start]
    for _, h, _ in cfg["phases"]:
        bounds.append(bounds[-1] + h)
    return cycle, bounds


@lru_cache(maxsize=4)
def book(path, cv, profile, seed):
    plan, cfg = settings(path)
    cycle, bounds = calendar(cfg, plan)
    count = plan["warmupCycles"] + 1 + plan["followupCycles"]
    phases = cfg["phases"]
    avg = sum(h * load for _, h, load in phases) / cycle
    t, rates = 0, []
    for _ in range(count):
        for _, h, load in phases:
            t += h
            rates.append((t, avg if profile == "regulier" else load))
    cfg = dict(cfg, warmup=bounds[0], arrivalEnd=t, processingCV=cv)
    return cfg, orders(cfg, avg, seed, rates)


class Observe:
    def __init__(self, jobs, cfg, plan):
        self.jobs = jobs
        self.p = cfg["bottleneck"]
        self.cycle, self.bounds = calendar(cfg, plan)
        self.plan = plan
        self.backlog = 0.
        self.phase = [dict(encours=0., actif=0., attente=0., arrivee_goulot=0., reglages=0.,
                           lots=0, expiration=0, operations=0, changements=0, rival_heures=0.,
                           regroupements_spontanes=0, regroupements_apres_attente=0,
                           attente_volontaire_lots_h=0.) for _ in range(4)]
        self.snapshots = {}
        self.setup = [0.] * len(jobs)
        self.rival_delay = [0.] * len(jobs)
        self.mean_work = cfg["processingHours"]
        self.batch_count = 0
        self.batch_phase = None
        self.current_series = None
        self.series_count = 0
        self.series_phase = None
        for m in self.phase:
            m.update(of_lots=0, series=0, of_series=0)
        self.below_since = self.recovery = None

    def phase_index(self, t):
        return next((i for i in range(4) if self.bounds[i] <= t < self.bounds[i+1]), None)

    def arrival(self, t, p, i):
        if p == self.p:
            work = self.jobs[i][3][p]
            self.backlog += work
            phase = self.phase_index(t)
            if phase is not None:
                self.phase[phase]["arrivee_goulot"] += work

    def batch(self, t, p, n, minimum, voluntary_wait=0):
        if p == self.p:
            if self.batch_phase is not None:
                self.phase[self.batch_phase]["of_lots"] += self.batch_count
            self.batch_count = 0
            phase = self.batch_phase = self.phase_index(t)
            if phase is not None:
                self.phase[phase]["lots"] += 1
                self.phase[phase]["expiration"] += n < minimum
                self.phase[phase]["regroupements_spontanes"] += n > 1 and voluntary_wait == 0
                self.phase[phase]["regroupements_apres_attente"] += n > 1 and voluntary_wait > 0
                self.phase[phase]["attente_volontaire_lots_h"] += voluntary_wait

    def start(self, t, p, i, setup, station):
        self.setup[i] += setup
        if p != self.p:
            return
        self.batch_count += 1
        family = self.jobs[i][2]
        if self.current_series != family:
            if self.series_phase is not None:
                self.phase[self.series_phase]["of_series"] += self.series_count
            self.series_count = 0
            self.series_phase = self.phase_index(t)
            if self.series_phase is not None:
                self.phase[self.series_phase]["series"] += 1
            self.current_series = family
        self.series_count += 1
        if station.family == family:
            for _, j in station.queue:
                if self.jobs[j][2] != family:
                    self.rival_delay[j] += self.jobs[i][3][p]
        self.backlog -= self.jobs[i][3][p]
        phase = self.phase_index(t)
        if phase is not None:
            m = self.phase[phase]
            m["operations"] += 1
            m["changements"] += setup > 0
            m["reglages"] += setup
            if station.family == self.jobs[i][2] and any(self.jobs[j][2] != station.family for _, j in station.queue):
                m["rival_heures"] += self.jobs[i][3][p]

    def interval(self, t, end, wip, station):
        a, _, peak, recovery, stop = self.bounds
        for point in (a-self.cycle, a, peak, stop):
            if t <= point < end:
                self.snapshots[point] = (wip, self.backlog)
        if end <= a or t >= stop:
            return
        for i in range(4):
            h = min(end, self.bounds[i+1]) - max(t, self.bounds[i])
            if h > 0:
                m = self.phase[i]
                m["encours"] += wip*h
                m["actif"] += (station.active is not None)*h
                if station.active is None and station.queue and not station.blocked:
                    m["attente"] += h
        if end > recovery and self.recovery is None:
            if self.backlog <= self.snapshots[peak][1] + self.plan["recoveryBandHours"]:
                if self.below_since is None:
                    self.below_since = max(t, recovery)
                if min(stop,end)-self.below_since >= self.plan["recoveryHoldHours"]:
                    self.recovery = self.below_since-recovery
            else:
                self.below_since = None

    def finish(self, shipped, releases):
        self.orders = [(i, self.phase_index(j[1]), releases[i], j[1], shipped[i], sum(j[3]), sum(self.mean_work[j[2]]), self.setup[i], self.rival_delay[i])
                       for i,j in enumerate(self.jobs) if self.bounds[0] <= j[1] < self.bounds[-1]]


def run(task):
    path, stage, profile, cv, w, minimum, review, seed = task
    plan, _ = settings(path)
    cfg, jobs = book(path, cv, profile, seed)
    cfg = dict(cfg, minLotSize=minimum, reviewAfter=review)
    obs = Observe(jobs, cfg, plan)
    window = w*cfg["workContentHours"]
    simulate(cfg, jobs, window, cfg["capacity"], cfg["size"], cfg["transfer"],
             [(obs.bounds[0],obs.bounds[-1])], observer=obs)
    folder = OUT / stage
    key = f"{profile}-{cv}-{w}-{minimum}-{review}-{seed}"
    with gzip.open(folder / (key+".csv.gz"), "wt") as f:
        writer = csv.writer(f)
        writer.writerow(["of","phase","lancement","promesse","livraison","travail","gamme","reglages_of","attente_rivale_goulot"])
        writer.writerows(obs.orders)
    common = dict(profil=profile, cv=cv, fenetre=w, minimum=minimum, revue=review, graine=seed)
    rows = []
    for idx,name in enumerate([s[0] for s in cfg["phases"]]+["global"]):
        cohort = [row for row in obs.orders if idx == 4 or row[1] == idx]
        m = obs.phase[idx].copy() if idx < 4 else {k:sum(p[k] for p in obs.phase) for k in obs.phase[0]}
        hours = obs.cycle if idx==4 else cfg["phases"][idx][1]
        m["encours"] /= hours
        m["actif"] /= hours
        m["recuperation"] = obs.recovery
        m["derive_precedente"] = obs.snapshots[obs.bounds[0]][0]-obs.snapshots[obs.bounds[0]-obs.cycle][0]
        m["derive_encours"] = obs.snapshots[obs.bounds[-1]][0]-obs.snapshots[obs.bounds[0]][0]
        m["derive_charge_file"] = obs.snapshots[obs.bounds[-1]][1]-obs.snapshots[obs.bounds[0]][1]
        m["demande_h"] = sum(j[3][obs.p] for j in jobs if (obs.bounds[0] if idx==4 else obs.bounds[idx]) <= j[0] < (obs.bounds[-1] if idx==4 else obs.bounds[idx+1]))
        rows.append(common | m | dict(phase=name,n=len(cohort),a_heure=sum(ship<=d for _,_,r,d,ship,*_ in cohort),
                    ratio95=np.quantile([(ship-r)/(d-r) for _,_,r,d,ship,*_ in cohort],.95) if cohort else None))
    return rows


def write_coverage(path, folder):
    """Mesure la demande client sur les périodes de la campagne."""
    plan, cfg = settings(path)
    families = cfg["processingHours"]
    with (folder / "mesures.csv").open() as stream:
        measurements = list(csv.DictReader(stream))
    measurements.sort(key=lambda row: (row["graine"], row["profil"], row["cv"]))
    output = folder / "couverture-demande.csv"
    with output.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["profil", "cv", "fenetre_h", "minimum", "revue", "graine",
                         "phase", "famille", "duree_phase_h", "demandes_of",
                         "frequence_of_par_h", "couverture_h", "couverture_sur_fenetre",
                         "otd_toutes_familles_pct"])
        previous = None
        for row in measurements:
            key = float(row["cv"]), row["profil"], int(row["graine"])
            if key != previous:
                _, jobs = book(path, *key)
                _, bounds = calendar(cfg, plan)
                periods = [(name, bounds[i], bounds[i+1]) for i, (name, _, _) in enumerate(cfg["phases"])]
                periods.append(("global", bounds[0], bounds[-1]))
                demand = {
                    name: (stop-start, Counter(f for arrival, _, f, _ in jobs if start <= arrival < stop))
                    for name, start, stop in periods
                }
                previous = key
            hours, counts = demand[row["phase"]]
            window = float(row["fenetre"]) * cfg["workContentHours"]
            minimum = int(row["minimum"])
            n = int(row["n"])
            for family in families:
                count = counts[family]
                coverage = minimum * hours / count if count else None
                writer.writerow([row["profil"], row["cv"], window, minimum, row["revue"],
                                 row["graine"], row["phase"], family, hours, count, count/hours,
                                 coverage, coverage/window if coverage is not None and window else None,
                                 100*int(row["a_heure"])/n if n else None])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=["exploration","confirmation"])
    parser.add_argument("--config", default=str(BASE/"scenario-dimensionnement.json"))
    parser.add_argument("--workers",type=int,default=4)
    args=parser.parse_args()
    plan,cfg=settings(args.config)
    folder=OUT/args.stage
    folder.mkdir(exist_ok=True,parents=True)
    (folder/"configuration.json").write_text(json.dumps(dict(plan=plan,usine=cfg,moteur_sha256=sha256((BASE/"scripts/run_congestion.py").read_bytes()).hexdigest()),indent=2))
    if args.stage=="exploration":
        specs=[(*row,0) for row in product(["regulier","pointe"],plan["cv"],plan["windows"],plan["minimums"])]
    else:
        specs=json.loads((OUT/"confirmation.json").read_text())
    first,n=plan[args.stage+"Seeds"]
    tasks=[(args.config,args.stage,*spec,seed) for seed in range(first,first+n) for spec in specs]
    with ProcessPoolExecutor(args.workers) as pool, (folder/"mesures.csv").open("w") as f:
        writer=None
        for rows in pool.map(run,tasks):
            if writer is None:
                writer=csv.DictWriter(f,fieldnames=rows[0])
                writer.writeheader()
            writer.writerows(rows)
            f.flush()
    # Un seul fichier transportable ; garder les observations identifiables par essai.
    members = [folder / (f"{p}-{cv}-{w}-{b}-{r}-{seed}.csv.gz")
               for _, _, p, cv, w, b, r, seed in tasks]
    pack_orders(folder, members)
    write_coverage(args.config, folder)


def pack_orders(folder, members):
    temporary = folder / "commandes.tmp.zip"
    with ZipFile(temporary, "w") as archive:
        for member in members:
            archive.write(member, member.name)
    temporary.replace(folder / "commandes.zip")
    for member in members:
        member.unlink()


if __name__=="__main__":
    main()
