"""Contrôle apparié des doublements, mêmes graines que la confirmation."""
import gzip
from concurrent.futures import ProcessPoolExecutor
from zipfile import ZipFile

import numpy as np
import pandas as pd
from dimensionnement import BASE, OUT, run

folder = OUT / "doublement"
plan = str(BASE / "scenario-dimensionnement.json")
seeds = range(18000, 18010)


def extra(task):
    w,b,i=task
    run((plan,"doublement","pointe",0.6,w,b,0,i))


def read(archive,w,b,i):
    name=f"pointe-0.6-{w}-{b}-0-{i}.csv.gz"
    local=folder/name
    with (local.open("rb") if local.exists() else archive.open(name)) as stream:
        return pd.read_csv(stream,compression="gzip").set_index("of").sort_index()


if __name__=="__main__":
    folder.mkdir(exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(extra,[(w,b,i) for w,b in [(12,5),(16,7),(24,10)] for i in seeds]))
    rows=[]
    with ZipFile(OUT/"confirmation/commandes.zip") as archive:
        for w,b in [(8,3),(8,4),(12,4),(12,5),(12,6),(16,6),(16,7),(24,6),(24,7),(24,8),(24,10)]:
            for i in seeds:
                a=read(archive,w,b,i)
                slack=a.promesse-a.lancement
                traverse=a.livraison-a.lancement
                # Diagnostic comptable à séquence de fabrication identique.
                full=w*54.334577
                blocked=slack<full-.001
                rows.append(dict(w=w,b=b,seed=i,n=len(a),good=(traverse<=slack).sum(),
                    good_full=(traverse<=full).sum(),limited=blocked.sum(),
                    late_limited=((traverse>slack)&blocked).sum(),
                    slack=slack.sum(),wait=(traverse-a.travail-a.reglages_of).sum(),
                    setup=a.reglages_of.sum(),work=a.travail.sum()))
    data=pd.DataFrame(rows)
    data.to_csv(folder/"mesures.csv",index=False)
    draws=np.random.default_rng(2026).integers(10,size=(20000,10))
    for key,g in data.groupby(["w","b"]):
        total=g.sum()
        ci=np.quantile(100*g.good.to_numpy()[draws].sum(1)/g.n.to_numpy()[draws].sum(1),[.025,.975])
        print(key, np.round([100*total.good/total.n,*ci,100*total.good_full/total.n,total.slack/total.n,total.wait/total.n,total.setup/total.n,total.late_limited,total.n-total.good],1))
