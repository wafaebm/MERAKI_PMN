# RAPPORT DE QUALITE DES DONNEES - MERAKI Group

## 1. Volumetrie

- ECLAT Beaute : 1507 lignes brutes
- LUMEN Maison : 1010 lignes brutes
- FORME Sport  : 1200 lignes brutes
- Total brut : 3717 lignes
- Total charge dans le modele : 3681 lignes
- Taux de rejet global : 0.97 %

## 2. Anomalies traitees par source

### ECLAT Beaute
- Doublons supprimes : 8
- Lignes rejetees (quantite <= 0) : 18
- Lignes rejetees (date invalide) : 0
- Lignes retenues : 1481
- Taux de rejet : 1.73 %

### LUMEN Maison
- Doublons supprimes : 10
- Lignes rejetees (quantite <= 0) : 0
- Lignes rejetees (date invalide) : 0
- Lignes retenues : 1000
- Taux de rejet : 0.99 %

### FORME Sport
- Doublons supprimes : 0
- Lignes rejetees (quantite <= 0) : 0
- Lignes rejetees (date invalide) : 0
- Montants manquants recalcules (prix x quantite) : 22
- Lignes retenues : 1200
- Taux de rejet : 0.0 %

## 3. Strategie de traitement

- **Doublons** : suppression (artefact technique d'export, fausserait le CA).
- **Quantites <= 0** : mise en quarantaine et tracage dans rejets.csv (rejet justifie, aucune donnee perdue en silence).
- **Valeurs manquantes (email, id_client)** : lignes conservees. Ces champs n'appartiennent pas au modele en etoile et n'invalident pas la vente ; seul le taux de completude est signale.
- **Montants manquants (FORME)** : recalcules a partir du prix unitaire x quantite (donnee reconstituable de facon fiable, non rejetee).
- **Casse des categories (FORME)** : normalisation avant mapping (ex : 'equipement/fitness' et 'Equipement/Fitness' fusionnes).

## 4. Categories produit

- Categories non mappees par la table de reference : 0
  Toutes les categories source ont une correspondance unifiee.


## 5. Limites connues du pipeline

- Perimetre limite a 3 marques (ECLAT, LUMEN, FORME) ; 2 marques (TENUE, VOLT) en feuille de route.
- Pas de date de livraison dans les sources : le controle 'livraison anterieure a la commande' n'est pas applicable a ce stade.
- Dimension client non integree (choix de modelisation, RGPD).
- Approche ETL Python adaptee a cette volumetrie ; migration ELT a prevoir pour le passage aux 5 marques (cf. ADR-001).