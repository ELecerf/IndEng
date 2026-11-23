"""Préparer la confirmation, puis publier les résultats de dimensionnement."""
import argparse
from zipfile import ZipFile
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from dimensionnement import BASE, OUT, settings

KEY = ["profil","cv","fenetre","minimum","revue"]


def summarize(stage, nseeds, target):
    data = pd.read_csv(OUT/stage/"mesures.csv")
    if not data.groupby(KEY+["phase"]).size().eq(nseeds).all():
        raise ValueError("Campagne incomplète")
    draws = np.random.default_rng(120).integers(nseeds,size=(5000,nseeds))
    references = {k:g.sort_values("graine") for k,g in data.query("minimum==1 and revue==0").groupby(["profil","cv","fenetre","phase"])}
    rows = []
    for key,g in data.groupby(KEY+["phase"]):
        g = g.sort_values("graine")
        good,n = g.a_heure.to_numpy(),g.n.to_numpy()
        rates = 100*good[draws].sum(axis=1)/n[draws].sum(axis=1)
        lo,hi = np.quantile(rates,[.025,.975])
        row=dict(zip(KEY+["phase"],key))
        row.update(otd=100*good.sum()/n.sum(),bas=lo,haut=hi,
                   statut="confirmé" if lo>=target else "insuffisant" if hi<target else "incertain",
                   encours=g.encours.mean(),reglages=g.reglages.mean(),attente=g.attente.mean(),
                   lot=g.get("of_lots",g.operations).sum()/g.lots.sum(),
                   serie=g.get("of_series",g.operations).sum()/max(1,g.get("series",g.changements).sum()),
                   recuperation=g.recuperation.mean(),reprises_observees=g.recuperation.count(),
                   derive=g.derive_encours.mean(), expiration=g.expiration.sum()/g.lots.sum(),
                   ratio95_moyen=g.ratio95.mean(),rival_heures=g.rival_heures.mean())
        base_key = (key[0], key[1], key[2], key[-1])
        ref = references.get(base_key)
        if ref is not None:
            if not np.array_equal(ref.n.to_numpy(), n):
                raise ValueError("Les politiques doivent partager la cohorte promise")
            delta = good - ref.a_heure.to_numpy()
            diff = 100*delta[draws].sum(axis=1)/n[draws].sum(axis=1)
            row.update(delta_points=100*delta.sum()/n.sum(),
                       delta_bas=np.quantile(diff,.025), delta_haut=np.quantile(diff,.975))
        rows.append(row)
    s=pd.DataFrame(rows)
    s.to_csv(OUT/stage/"synthese.csv",index=False)
    return s


def select(s,plan):
    specs=set()
    for (p,cv,w),g in s.query("phase=='global'").groupby(KEY[:3]):
        good=g[g.otd>=plan["target"]]
        edge=int(good.minimum.max()) if len(good) else 1
        for b in range(max(1,edge-1),min(12,edge+2)+1):
            specs.add((p,cv,w,b,0))
        for cap in [0,*plan["review"]]:
            specs.add((p,cv,w,1,cap))
    for p in s.profil.unique():
        for w in plan["intermediateWindows"]:
            for b in (1,2,4,6):
                specs.add((p,0.6,w,b,0))
    (OUT/"confirmation.json").write_text(json.dumps(sorted(specs),indent=1))


def figures(ex,co,work):
    fig,axes=plt.subplots(2,3,figsize=(12,6.8),sharex=True,sharey=True,layout="constrained")
    for (profile,cv),g in ex.query("phase=='global'").groupby(["profil","cv"]):
        ax=axes[int(profile=="pointe"),[.2,.6,1.].index(cv)]
        for w,h in g.groupby("fenetre"):
            ax.plot(h.minimum,h.otd,"o-",label=f"{w*work:.0f} h")
        ax.axhline(95,color="gray",ls=":")
        ax.set(title=f"Charge {profile} · dispersion {cv:g}",xticks=[1,2,4,6,8,12])
        ax.grid(alpha=.2)
    axes[0,0].legend(title="Avance")
    fig.supxlabel("Minimum de production par famille (OF)")
    fig.supylabel("Livraisons à l’heure (%)")
    fig.savefig(OUT/"dimensionnement.png",dpi=160)
    plt.close(fig)
    ref=pd.read_csv(BASE/"results/lot-fenetre-coef/figure_u_stats.csv")
    fig,axes=plt.subplots(1,2,figsize=(11,4.5),sharey=True,layout="constrained")
    for key,label in [("temoin","Minimum de 1"),("k025","Minimum croissant")]:
        g=ref[ref.variante==key]
        axes[0].plot(g.fenetre,g.otd,"o-",ms=3,label=label)
    for b,g in co.query("phase=='global' and profil=='pointe' and cv==0.6 and revue==0").groupby("minimum"):
        if b in (1,2,4,6):
            g=g.sort_values("fenetre")
            axes[1].plot(g.fenetre*work,g.otd,"o-",ms=3,label=f"Minimum de {b}")
    axes[0].set(title="Campagne d’origine",ylabel="Livraisons à l’heure (%) · meilleur service en bas",ylim=(103,-3))
    axes[1].set_title("Nouvel essai · pointe et variabilité moyenne")
    for ax in axes:
        ax.set_xlabel("Avance au lancement (heures)")
        ax.grid(alpha=.25)
        ax.legend()
    fig.savefig(OUT/"lecture-inversee.png",dpi=160)
    plt.close(fig)


def criterion(plan,co):
    # Calibrage par configuration sur les commandes de l’exploration uniquement.
    params={}
    errors={cv:[] for cv in plan["cv"]}
    def read_orders(stage,key):
        p,cv,w,b,review=key
        seeds=plan[stage+"Seeds"]
        names = [f"{p}-{cv}-{int(w)}-{int(b)}-{int(review)}-{i}.csv.gz" for i in range(seeds[0],sum(seeds))]
        archive = OUT/stage/"commandes.zip"
        if archive.exists():
            with ZipFile(archive) as files:
                return pd.concat([pd.read_csv(files.open(n), compression="gzip") for n in names], ignore_index=True)
        return pd.concat([pd.read_csv(OUT/stage/n) for n in names], ignore_index=True)
    ex=pd.read_csv(OUT/"exploration/synthese.csv").query("phase=='global'")
    for key in ex[KEY].itertuples(index=False,name=None):
        a=read_orders("exploration",key)
        wait=a.livraison-a.lancement-a.travail-a.reglages_of
        residual=a.livraison-a.lancement-a.gamme
        mu=wait.mean()+a.reglages_of.mean()
        sigma=residual.std()
        params[key]=(mu,sigma)
        errors[key[1]].extend((residual-mu)/sigma)
    k={cv:float(np.quantile(v,.95)) for cv,v in errors.items()}
    rows=[]
    for key in co.query("phase=='global' and revue==0")[KEY].itertuples(index=False,name=None):
        if key not in params:
            continue
        a=read_orders("confirmation",key)
        mu,sigma=params[key]
        estimate=a.gamme+mu+k[key[1]]*sigma
        for phase,mask in [("global",a.phase>=0),("pic",a.phase==2)]:
            cutoff=float(np.quantile((estimate/(a.promesse-a.lancement))[mask],.95))
            observed=100*(a.livraison[mask]<=a.promesse[mask]).mean()
            rows.append(dict(zip(KEY,key))|dict(phase=phase,coefficient=k[key[1]],ratio_prevu=cutoff,
                        couverture=(a.livraison[mask]-a.lancement[mask]<=estimate[mask]).mean(),otd=observed,
                        sur=cutoff<=1,faux_sur=cutoff<=1 and observed<plan["target"],
                        refus_inutile=cutoff>1 and observed>=plan["target"]))
    pd.DataFrame(rows).to_csv(OUT/"validation-critere.csv",index=False)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode",choices=["preparer","publier"])
    ap.add_argument("--config",default=str(BASE/"scenario-dimensionnement.json"))
    args=ap.parse_args()
    plan,cfg=settings(args.config)
    ex=summarize("exploration",plan["explorationSeeds"][1],plan["target"])
    if args.mode=="preparer":
        select(ex,plan)
        return
    co=summarize("confirmation",plan["confirmationSeeds"][1],plan["target"])
    figures(ex,co,cfg["workContentHours"])
    criterion(plan,co)
    table=[]
    for (cv,w,p),g in co.query("phase=='global' and revue==0").groupby(["cv","fenetre","profil"]):
        if w not in plan["windows"]:
            continue
        good=g[g.statut=="confirmé"]
        r=(good.sort_values("minimum").iloc[-1] if len(good) else g[g.minimum==1].iloc[0])
        peak=co[(co.phase=="pic")&(co.profil==p)&(co.cv==cv)&(co.fenetre==w)&(co.minimum==r.minimum)&(co.revue==0)].iloc[0]
        table.append(dict(cv=cv,fenetre=w,profil=p,maximum=int(r.minimum) if len(good) else None,
                          minimum_mesure=int(r.minimum),otd=r.otd,bas=r.bas,haut=r.haut,otd_pic=peak.otd,
                          lot=r.lot,serie=r.serie,reglages=r.reglages,recuperation=r.recuperation,
                          reprises_observees=r.reprises_observees))
    pd.DataFrame(table).to_csv(OUT/"decision.csv",index=False)
    from note_dimensionnement import publish
    publish(cfg["workContentHours"])


if __name__=="__main__":
    main()
