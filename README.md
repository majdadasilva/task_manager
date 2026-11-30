# Task Manager

Application de gestion de tâches full-stack : **HTML / CSS / JavaScript** côté frontend, **Python** côté backend. Aucune dépendance externe : le serveur utilise uniquement la bibliothèque standard de Python.

## Fonctionnalités

- Créer, modifier, supprimer et changer le statut d'une tâche (à faire → en cours → terminée).
- Titre, description, priorité (basse / moyenne / haute), date d'échéance.
- Recherche textuelle, filtres par statut et priorité, plusieurs tris.
- Statistiques en temps réel et mise en évidence des tâches en retard.
- Interface responsive, thème clair / sombre, notifications, raccourci `N` pour créer une tâche.
- API REST JSON avec validation des données et persistance dans un fichier JSON.

## Structure

```
task_manager/
├── run.py                 # point d'entrée du serveur
├── backend/
│   ├── __init__.py
│   ├── server.py          # serveur HTTP, routage API et fichiers statiques
│   ├── storage.py         # persistance JSON (verrou + écriture atomique)
│   ├── validation.py      # validation des données
│   └── test_api.py        # tests d'intégration
├── frontend/
│   ├── index.html
│   ├── styles.css
│   └── app.js
└── data/
    └── tasks.json         # généré automatiquement (non versionné)
```

## Démarrage

Python 3.10 ou plus récent est requis.

```bash
python run.py
```

Ouvrez ensuite <http://127.0.0.1:8000>.

Options disponibles :

```bash
python run.py --host 0.0.0.0 --port 8080 --data chemin/vers/tasks.json
```

Arrêt du serveur : `Ctrl+C`.

## API REST

| Méthode | Route | Description |
| --- | --- | --- |
| `GET` | `/api/health` | État du serveur |
| `GET` | `/api/stats` | Compteurs par statut |
| `GET` | `/api/tasks` | Liste filtrée et triée |
| `POST` | `/api/tasks` | Créer une tâche |
| `GET` | `/api/tasks/{id}` | Récupérer une tâche |
| `PATCH` | `/api/tasks/{id}` | Mise à jour partielle |
| `DELETE` | `/api/tasks/{id}` | Supprimer une tâche |

Paramètres de `GET /api/tasks` : `q`, `status`, `priority`, `sort` (`created_desc`, `created_asc`, `due_asc`, `due_desc`, `priority_desc`, `title_asc`).

Exemple de création :

```bash
curl -X POST http://127.0.0.1:8000/api/tasks \
  -H "Content-Type: application/json" \
  -d '{"title":"Préparer la réunion","priority":"high","due_date":"2026-12-05"}'
```

## Tests

```bash
python -m unittest backend.test_api -v
```

Les tests lancent un vrai serveur sur un port éphémère avec un fichier de données temporaire : aucun impact sur vos tâches.
