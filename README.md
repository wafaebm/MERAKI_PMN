# MERAKI Group — Pipeline de données unifiées

Pipeline ETL consolidant les données de 3 marques e-commerce
(ÉCLAT Beauté, LUMEN Maison, FORME Sport) dans un modèle en étoile.

## Contexte
MERAKI Group est une holding regroupant 5 marques e-commerce dont les
données sont hétérogènes et non intégrées. Ce projet livre une première
version d'une plateforme unifiée automatisant la consolidation des données.

## Structure du projet
- `sources/`    : données brutes des marques (CSV et XML)
- `reference/`  : table de référence des catégories produit
- `outputs/`    : résultats générés (CSV, base SQL, rapports)
- `pipeline_meraki.py` : script principal du pipeline

## Lancer le pipeline
python pipeline_meraki.py

## Sorties générées (dans outputs/)
- Modèle en étoile en CSV : fait_ventes, dim_marque, dim_produit, dim_date
- Base SQL SQLite : meraki.db
- Rapport de qualité : rapport_qualite.md
- Requêtes SQL de démonstration : requetes_demonstration.md
- Lignes rejetées et tracées : rejets.csv

## Périmètre
3 marques intégrées cette semaine (ÉCLAT, LUMEN, FORME) ;
2 marques (TENUE, VOLT) documentées en feuille de route.

## Technologies
Python (pandas), SQLite

## Auteurs
Wafae Boutahri El Moustachir — Isra'a Mesbahi