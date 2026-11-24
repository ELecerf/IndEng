# Dimensionner les regroupements

L’essai distingue la taille minimale attendue au poste, le lot technique (16 OF au plus) et la série de même famille qui peut enchaîner plusieurs lots. Le transfert est unitaire. Le poste préfère sa famille courante si elle est admissible. Au bout de 168 h d’attente du plus ancien OF d’une famille, cette famille devient admissible même sous le minimum. Elle peut encore attendre un poste occupé ou une famille prioritaire. Une arrivée compatible peut rejoindre le lot en cours.

## Rejouer la campagne

Depuis le dossier `sdbr-mini-usine`, avec le Python du projet :

```sh
python scripts/dimensionnement.py exploration
python scripts/analyse_dimensionnement.py preparer
python scripts/dimensionnement.py confirmation
python scripts/analyse_dimensionnement.py publier
```

Chaque étape utilise `scenario-dimensionnement.json` et accepte `--config`. Les simulations acceptent `--workers`. Le dossier results/dimensionnement contient les sorties. Conserver la même configuration pour les quatre commandes. La configuration d’usine résolue et l’empreinte du moteur figurent dans chaque campagne. Les graines d’exploration et de confirmation sont indépendantes. Le générateur conserve les mêmes OF en utilisant la charge cumulée pour construire les dates d’arrivée. Les durées lognormales conservent les moyennes par poste et famille.

Deux cycles complets précèdent la mesure ; un cycle complet d’arrivées la suit, puis la ligne est vidée. Les répétitions mesurent toutes les promesses du troisième cycle, y compris les livraisons tardives. Les colonnes de dérive comparent les encours et les files au même instant de cycles successifs. Une dérive importante appelle une vérification sur horizon allongé. La charge de référence inclut une provision de réglages unitaires liée au mélange des familles. La charge de travail observée (demande_h, arrivee_goulot) compte les seules heures opératoires ; les réglages sont suivis à part.

## Indicateurs et interprétation

- L’OTD est le rapport des sommes « à l’heure / promis ». Les intervalles à 95 % sont des percentiles de 5 000 rééchantillonnages de répétitions entières. Chaque politique utilise les mêmes tirages bootstrap. Les résultats par phase concernent la date promise, indépendamment du cycle de lancement de l’OF.
- La durée de récupération est mesurée à partir de la fin de la pointe. Le travail opératoire en attente au goulot (y compris les OF réservés, hors OF déjà engagé) doit revenir sous sa valeur de début de pointe plus 7 h pendant au moins 24 h consécutives. La moyenne exclut les récupérations inachevées ; le nombre observé accompagne cette moyenne.
- Lots, séries et expirations sont mesurés au goulot. La taille réalisée est attribuée à la phase de début. Les heures de concurrence comptent les opérations qui poursuivent la même famille pendant qu’une autre est prête. Le fichier par OF indique le temps cumulé subi par chaque concurrent déjà en file. Un OF qui arrive pendant l’opération en cours est exclu de cette mesure.
- La confirmation examine les entiers voisins du dernier minimum dont l’OTD moyen atteint 95 % en exploration, ainsi que le minimum de un. Pour l’essai de durée, un poste réexamine après 2, 4 ou 8 OF consécutifs, y compris entre lots techniques ; s’il existe une famille concurrente en file, la plus ancienne passe. Les fenêtres intermédiaires sont testées sous variabilité moyenne. Les choix sont figés dans confirmation.json avant le tirage des nouvelles commandes.
- Le critère prévisionnel utilise les réglages et l’attente moyens mesurés en exploration pour la configuration, la gamme nominale de chaque OF et une marge en écarts types des erreurs de traversée. Le coefficient est le percentile 95 des erreurs standardisées de la même classe de variabilité. Les mesures par configuration sont utilisées seulement lorsqu’elles existent en exploration. La validation indépendante distingue la couverture des temps de traversée, les faux accords et les refus inutiles. Cette méthode exige un historique représentatif de l’atelier.

### Couverture de la demande

Chaque campagne produit un fichier `couverture-demande.csv`, avec une ligne par famille, phase et répétition pour chaque réglage. La fréquence est le nombre de commandes reçues pour cette famille divisé par la durée de la phase. La couverture est le minimum de lot divisé par cette fréquence. Le rapport divise ensuite la couverture par la fenêtre maximale autorisée en heures. Une famille sans réception sur la période garde une fréquence de zéro et une couverture vide. Le service indiqué concerne toutes les familles et les commandes promises pendant la phase. Le rapprochement porte donc sur les mêmes réglages et périodes, avec la date de réception pour la demande et la date promise pour le service.

### Paramétrage direct par couverture

Le moteur accepte coveragePercent (0 à 100), familyDemandRates (fréquences par famille en OF/h) et, pour une fenêtre propre à chaque OF, orderWindowsHours. Le minimum est arrondi à l’entier le plus proche, avec un plancher d’un OF. Le plafond technique du lot est augmenté automatiquement pour permettre ce minimum. Les campagnes carte_otd et plan_pourcentages utilisent ce calcul commun. Une couverture de 100 % avec une fenêtre de 1 000 h et une demande de 0,04 OF/h donne 40 OF minimum, même si le plafond historique était 16.

Les tampons intermédiaires et la limite d’attente continuent à intervenir dans le comportement physique du poste. Le minimum demandé peut donc dépasser le lot réellement formé, notamment après expiration de l’attente maximale. Les anciennes cartes calculées avec plafonnement à 16 restent des résultats de l’ancienne règle et nécessitent une nouvelle exécution pour représenter cette version.

### Regroupement spontané ou obtenu par attente

La carte enregistre désormais l’origine de chaque regroupement, au total et pour chaque poste :

- `regroupements_spontanes` : le minimum compatible est déjà présent lorsque le poste devient disponible ;
- `regroupements_apres_attente` : le poste est disponible et possède du travail, mais attend volontairement de nouveaux OF compatibles pour atteindre le minimum ;
- `attente_volontaire_lots_h` : somme de ces attentes, hors temps pendant lequel le poste était encore occupé ;
- `taille_regroupement_moyenne` : nombre moyen d’OF dans les regroupements observés.

Les suffixes `_p1`, `_p2`, etc. donnent les mêmes compteurs par poste. Les infobulles de la carte HTML montrent les deux origines et l’attente cumulée. Il faut recalculer la campagne pour remplir ces nouvelles colonnes : un ancien CSV ne contient pas cette information.

### Part de la fenêtre consommée par le travail : W/F

Pour chaque OF, `W` est la somme de ses temps opératoires sur tous les postes et `F` sa fenêtre entre lancement autorisé et date promise. La campagne enregistre la moyenne et le percentile 90 de `100 × W/F` parmi les OF dont la promesse est mesurée. Le troisième graphique de la carte HTML montre l’OTD en fonction du `W/F` moyen, avec une courbe par couverture de regroupement. L’axe est logarithmique afin de rendre visibles les valeurs proches de 1 %.

Cette représentation sépare deux effets : `W/F` indique combien de marge temporelle possède un OF avant même les files et les aléas ; la couverture du regroupement indique quelle part de cette marge le poste est autorisé à consommer pour constituer un lot.
