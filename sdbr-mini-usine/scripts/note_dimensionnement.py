"""Rendu du bilan de campagne en HTML autonome."""
import base64
from html import escape

import pandas as pd
from dimensionnement import OUT


def num(x, digits=1):
    return f"{x:.{digits}f}".replace(".", ",")


def image(file,alt):
    payload=base64.b64encode((OUT/file).read_bytes()).decode()
    return f'<figure><img alt="{escape(alt)}" src="data:image/png;base64,{payload}"><figcaption>{alt}</figcaption></figure>'


def publish(work):
    decision=pd.read_csv(OUT/"decision.csv")
    validation=pd.read_csv(OUT/"validation-critere.csv")
    summary=pd.read_csv(OUT/"confirmation/synthese.csv")
    overview=[]
    for (cv,w),g in decision.groupby(["cv","fenetre"]):
        cells=[]
        for profile in ("regulier","pointe"):
            r=g[g.profil==profile].iloc[0]
            cells.append(f"{int(r.maximum)} OF" if pd.notna(r.maximum) else "Aucun confirmé")
            cells.append(f"{num(r.otd)} % / {num(r.otd_pic)} %")
        overview.append([["Faible","Moyenne","Forte"][[.2,.6,1.].index(cv)],round(w*work),*cells])
    table=pd.DataFrame(overview,columns=["Variabilité","Avance (h)","Régulier · minimum maximal","À l’heure · cycle / phase centrale","Avec pointe · minimum maximal","À l’heure · cycle / pointe"]).to_html(index=False)
    note=["<title>Quelle taille de lot peut-on attendre ?</title><style>body{font:17px/1.5 Arial;color:#18313a;max-width:980px;margin:auto;padding:24px}h1,h2{line-height:1.15}table{width:100%;border-collapse:collapse;font-size:.87em}td,th{border-bottom:1px solid #c4d3d3;padding:.4em;text-align:left}img{width:100%}figure{margin:1em 0}figcaption{font-size:.9em}section{overflow-x:auto}</style>",
          "<h1>Combien d’ordres peut-on attendre avant de démarrer ?</h1><p>Une avance au lancement donne du temps pour regrouper les ordres compatibles. Deux dépenses consomment cette avance : attendre que la série soit prête et faire patienter les autres familles pendant son passage. La bonne question pour l’atelier est de savoir combien d’ordres il peut exiger tout en protégeant les dates promises.</p>",
          "<h2>Le minimum compatible avec 95 % des livraisons à l’heure</h2><p>Pour chaque avance, le tableau retient le plus grand minimum testé dont la borne basse à 95 % atteint l’objectif sur dix nouveaux carnets. Si aucun réglage n’est confirmé, la colonne de service indique le résultat obtenu en démarrant dès le premier ordre. Le service de la pointe est mesuré sur les commandes promises pendant cette phase.</p><section>",table,"</section>",
          image("dimensionnement.png","Exploration sur dix carnets. Chaque courbe garde la même avance et fait varier le minimum de production. La ligne pointillée représente l’objectif de service."),
          "<h2>Pourquoi le service peut se dégrader quand on lance plus tôt</h2>",
          image("lecture-inversee.png","Le meilleur service se lit en bas. À gauche, la règle progressive augmente le minimum lorsque l’avance augmente. À droite, chaque courbe maintient le minimum fixe ; les comparaisons portent sur de nouveaux carnets et une usine déjà en fonctionnement."),
          "<p>Les deux panneaux répondent à des questions différentes. Le premier montre ce qui peut arriver si les postes exigent davantage d’ordres à mesure que l’on lance plus tôt. Le second permet de choisir le minimum pour une avance donnée. Les points sont des moyennes observées ; les segments relient uniquement les avances testées.</p>",
          "<h2>Faut-il interrompre une série déjà engagée ?</h2>"]
    g=summary.query("phase=='global' and profil=='pointe' and fenetre==8 and minimum==1 and cv==1").sort_values("revue")
    for row in g.itertuples():
        rule="Sans réexamen imposé" if row.revue==0 else f"Réexamen après {row.revue} OF consécutifs"
        note.append(f"<p>{rule} : {num(row.otd)} % livrés à l’heure et {num(row.reglages,0)} heures de réglage au goulot par cycle de 2 400 h (forte variabilité, 435 heures d’avance). Un changement de famille intervient seulement si un concurrent attend.</p>")
    note.append("<h2>Peut-on décider avec une marge en écarts types ?</h2><p>Pour chaque OF, on additionne sa gamme, les réglages et l’attente moyens du réglage étudié, puis une marge en écarts types. Les dix premiers carnets servent à estimer ces durées. Les dix suivants servent à vérifier les erreurs. Un réglage est déclaré sûr si, pour au moins 95 % des OF, cette estimation tient dans le délai entre lancement et promesse.</p>")
    row=decision.query("cv==0.6 and fenetre==8 and profil=='pointe'").iloc[0]
    note.insert(4,f"<p>Avec une variabilité moyenne, environ 435 heures d’avance et une pointe de charge, le plus grand minimum confirmé est de <b>{int(row.maximum)} OF</b>. Il donne des séries de {num(row.serie)} OF en moyenne au goulot. Le service atteint {num(row.otd)} % sur le cycle et {num(row.otd_pic)} % pendant la pointe.</p>")
    for phase,label in [("global","Sur le cycle"),("pic","Pour les promesses de la phase centrale")]:
        v=validation[validation.phase==phase]
        note.append(f"<p>{label}, la règle donne {v.sur.sum()} accords sur {len(v)} configurations comparables. Parmi ces accords, {v.faux_sur.sum()} manquent effectivement 95 % de livraisons à l’heure. Elle écarte aussi {v.refus_inutile.sum()} configurations qui atteignent l’objectif observé.</p>")
    coefficients=validation.groupby("cv").coefficient.first()
    note.append("<p>Marges calibrées en multiples de l’écart type de l’erreur : "+", ".join(num(k,2) for k in coefficients)+" pour les variabilités faible, moyenne et forte. Elles incluent les attentes observées en atelier.</p>")
    note.append("<p>Cette marge nécessite un historique de traversée pour chaque réglage. Pour une configuration nouvelle ou une autre fréquence de commandes par famille, la table reste à étalonner sur les données d’atelier.</p>")
    (OUT/"note-operations.html").write_text('<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'+"".join(note)+"</html>")


if __name__=="__main__":
    import json
    cfg=json.loads((OUT/"confirmation/configuration.json").read_text())
    publish(cfg["usine"]["workContentHours"])
