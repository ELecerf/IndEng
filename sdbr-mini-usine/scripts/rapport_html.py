"""Générer rapport-manager.html à partir des résultats publiés de lot-fenetre-coef."""
import argparse
import base64
import csv
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "results/lot-fenetre-coef/figure_u_stats.csv"
POLICIES = {"temoin": "Minimum fixe de 1", "k025": "Minimum progressif"}


def number(value):
    return f"{value:.1f}".replace(".", ",")


def campaign_figure(name, caption):
    data = (DATA.parent / f"slide_{name}.png").read_bytes()
    encoded = base64.b64encode(data).decode("ascii")
    return (f'<figure><img src="data:image/png;base64,{encoded}" alt="{caption}">'
            f'<figcaption>{caption}</figcaption></figure>')


def build():
    series = {key: {} for key in POLICIES}
    hours = {}
    with DATA.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            hours[round(float(row["xW"]), 1)] = float(row["fenetre"])
            if row["variante"] in series:
                series[row["variante"]][round(float(row["xW"]), 1)] = {
                    key: float(row[key]) for key in ("otd", "encours", "lot")}
    rows = []
    for window in (2, 5, 8, 24, 30, 45):
        fixed = series["temoin"][window]
        progressive = series["k025"][window]
        rows.append(f"<tr><th scope='row'>{hours[window]:.0f} h</th><td>{number(fixed['otd'])} %</td>"
                    f"<td>{number(progressive['otd'])} %</td><td>{number(progressive['lot'])}</td>"
                    f"<td>{progressive['encours']:.0f}</td></tr>")
    return """<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Quand lancer les ordres de fabrication ?</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#edf3f1;color:#172e34;font:17px/1.5 "Source Sans 3",Arial,sans-serif}main{max-width:840px;margin:auto;background:white;padding:clamp(18px,5vw,54px)}
h1,h2{line-height:1.12;text-wrap:balance}h1{font: bold clamp(32px,5vw,50px)/1.05 Georgia,serif;margin:.3em 0}h2{font-size:22px;margin:1.25em 0 .45em}p{margin:.55em 0}.lead{font-size:1.13em}.legend,figcaption,footer{font-size:.87em;color:#42565c}figure{margin:1em 0}figure img{width:100%;height:auto;display:block}svg text{font:12px Arial;fill:#344b50}.legend{display:flex;gap:20px;flex-wrap:wrap}.legend span:before{content:"";width:26px;display:inline-block;vertical-align:middle;margin-right:6px;border-top:3px dashed #334c66}.legend span+span:before{border-top:3px solid #a63f1b}
table{border-collapse:collapse;width:100%;font-size:.9em;font-variant-numeric:tabular-nums}th,td{padding:.4em;text-align:right;border-bottom:1px solid #cfdad9}th:first-child{text-align:left}thead{background:#edf3f1}.action{border-left:4px solid #177166;padding-left:14px}footer{margin-top:1.5em}a{color:#14565c}
@page{size:A4;margin:15mm}@media print{body{background:white;font-size:10pt}main{padding:0;max-width:none}h1{font-size:24pt}h2{font-size:14pt}svg{max-height:45mm}figure,table{break-inside:avoid}footer{font-size:8pt}}
</style><main><header><h1>Quand lancer les ordres de fabrication ?</h1>
<p class="lead">Dans la mini-usine, lancer les ordres de fabrication plus tôt aide d’abord à tenir les promesses clients. Le risque apparaît quand les postes profitent aussi de cette avance pour exiger davantage d’ordres de la même famille avant de démarrer.</p></header>
<h2>Deux règles de lot sur les mêmes commandes</h2>
<p>La <b>fenêtre de lancement</b> est l’avance autorisée avant la date promise. Un ordre déjà connu peut entrer en atelier dès que cette fenêtre s’ouvre. En suivant la gamme d’un ordre de fabrication (OF), on additionne les temps opératoires de ses dix opérations. Cette somme vaut en moyenne <b>54 heures par OF</b>, hors attente. Sur les graphiques, elle est repérée par la lettre W. Au repère 5, on autorise donc le lancement environ 272 heures avant la date promise.</p>
""" + campaign_figure("otd", "L’axe vertical donne le pourcentage d’ordres livrés à la date promise ou avant. La courbe « temoin » correspond au démarrage dès le premier ordre. La courbe « k025 » correspond à la règle de regroupement étudiée ci-dessous. Les barres indiquent les intervalles à 95 %.") + """
<p>Avec le minimum fixe, un poste peut démarrer dès le premier ordre et regrouper ceux qui sont disponibles. Avec la règle progressive, plus on lance tôt, plus le poste attend d’ordres de la même famille avant de démarrer. Par exemple, avec 435 heures d’avance, il en faut deux. Avec 1 304 heures, il en faut six.</p>
<table><thead><tr><th>Avance au lancement</th><th>À l’heure<br>minimum fixe</th><th>À l’heure<br>minimum croissant</th><th>Lot moyen<br>progressif (ordres)</th><th>Encours moyen<br>progressif (ordres)</th></tr></thead><tbody>""" + "".join(rows) + """</tbody></table>
<h2>Le premier signal se voit dans l’atelier</h2>
<p>Quand l’avance passe de 272 à 435 heures, la part livrée à l’heure reste proche de 99 % avec la règle progressive, mais l’encours passe déjà de 10 à 18 ordres. Avec 1 630 heures d’avance, près de 98 ordres sont en atelier et environ un sur quatre est livré en retard. Attendre des ordres compatibles consomme une partie de l’avance accordée. Avec 2 445 heures d’avance, les postes autorisés à démarrer dès le premier ordre livrent encore 100 % à l’heure. Dans cet essai, la baisse apparaît lorsque les postes attendent de réunir davantage d’ordres avant de travailler.</p>
""" + campaign_figure("meca", "Les ronds orange donnent le nombre moyen d’ordres regroupés quand le minimum augmente sur l’axe gauche. Les carrés bleus donnent le nombre moyen d’ordres en atelier quand un ordre suffit pour démarrer sur l’axe droit. Le tableau indique l’encours avec le minimum croissant.") + """
<h2>Quelle marge reste-t-il à la livraison ?</h2>
""" + campaign_figure("zones", "Avec le minimum croissant, les zones verte, jaune et rouge correspondent aux trois tiers du temps disponible entre lancement et date promise. En noir figurent les ordres terminés après la date promise.") + """
<h2>Combien d’ordres peut-on attendre avant de démarrer ?</h2>
<p>Une seconde étude garde l’avance constante puis fait varier le minimum exigé. Elle distingue trois niveaux de variabilité et compare une charge régulière à une pointe temporaire à 130 % au goulot. La <a href="results/dimensionnement/note-operations.html">table de dimensionnement et les courbes à lecture inversée</a> donnent les résultats.</p>
<h2>Quelle décision tester ?</h2>
<p class="action">Autoriser un lancement 272 heures avant la date promise comme point de départ pour un essai sur cette ligne. Garder le minimum de lot fixe pendant qu’on ajuste la fenêtre. Suivre ensemble les livraisons à l’heure, l’encours et le temps passé au goulot à attendre une famille compatible. Si l’encours monte sans gain de service, examiner cette attente avant d’allonger encore la fenêtre.</p>
<footer><b>Périmètre de l’essai.</b> Dix postes, quatre familles, goulot au cinquième poste, 25 % de surcapacité nominale ailleurs et transfert unitaire. Délais clients d’environ 543 à 2 173 heures, charge variant de 70 à 130 %, attente maximale prévue pour réunir un lot de 168 h. Pour chaque avance au lancement, les cinq règles sont testées sur les mêmes dix séries de commandes, soit 900 essais au total. Les moyennes situent une plage à tester en atelier, avec une incertitude sur la meilleure fenêtre précise.
<p>Sources de la campagne · <a href="scenario-lot-fenetre-coef.json">Paramètres</a> · <a href="results/lot-fenetre-coef/figure_u_stats.csv">Moyennes et intervalles à 95 %</a> · <a href="lot-fenetre-coef.md">Étude complète</a></p></footer></main></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=BASE / "rapport-manager.html")
    args = parser.parse_args()
    args.out.write_text(build(), encoding="utf-8")
