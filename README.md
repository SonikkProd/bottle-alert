# 🍾 Bottle Alert - The Bloom Night Club 2.0

Application web temps réel pour la gestion des envois de bouteilles en boîte de nuit. Communication instantanée entre le poste Bar et le poste DJ via WebSockets.

![Version](https://img.shields.io/badge/version-2.0-blue)
![Flask](https://img.shields.io/badge/Flask-3.0.3-green)
![Python](https://img.shields.io/badge/Python-3.8+-yellow)
![License](https://img.shields.io/badge/license-MIT-purple)

---

## 📋 Table des matières

- [Vue d'ensemble](#-vue-densemble)
- [Fonctionnalités](#-fonctionnalités)
- [Architecture](#-architecture)
- [Installation](#-installation)
- [Utilisation](#-utilisation)
- [Configuration](#-configuration)
- [Structure du projet](#-structure-du-projet)
- [API WebSocket](#-api-websocket)
- [Sécurité](#-sécurité)
- [Améliorations futures](#-améliorations-futures)

---

## 🎯 Vue d'ensemble

**Bottle Alert** est une solution complète pour gérer les envois de bouteilles dans un nightclub. L'application permet :

- Au **personnel du bar** d'alerter instantanément le DJ lorsqu'une bouteille est commandée
- Au **DJ** de recevoir des notifications visuelles et sonores avec les détails de la commande
- De gérer le **stock de bouteilles** en temps réel (catégories, marques, quantités)
- De consulter l'**historique** complet des envois

### Cas d'usage typique

1. Un client VIP commande une bouteille de champagne
2. Le barman clique sur la zone "VIP" depuis l'iPad du bar
3. Il renseigne le nom du client, le montant et une éventuelle demande musicale
4. Le DJ reçoit une alerte plein écran avec flash lumineux, vibrations et son
5. Le DJ valide en cliquant "OK"
6. Le barman reçoit une confirmation visuelle (overlay vert)
7. La bouteille est envoyée avec mise en scène musicale

---

## ✨ Fonctionnalités

### 🍸 Poste Bar (`/bar`)

- **Sélection rapide** de zones prédéfinies :
  - 👑 VIP
  - 💎 ULTRA VIP
  - 🅿️⬅️ PREMIUM GAUCHE
  - 🅿️➡️ PREMIUM DROIT

- **Formulaire d'envoi** avec :
  - Nom du client (optionnel)
  - Montant (optionnel)
  - Demande musicale oui/non + texte libre

- **Feedback visuel** :
  - Statut en temps réel (prêt / en attente / confirmé)
  - Overlay plein écran avec flash vert lors de la confirmation DJ
  - Vibrations (sur appareils compatibles)

### 🎵 Poste DJ (`/dj`)

- **Alertes plein écran** avec :
  - Flash lumineux animé (loop continu)
  - Vibrations multiples (200ms, 100ms, 200ms, 100ms, 300ms)
  - Son bip à 880Hz
  - Animations CSS (pulse, wiggle)

- **Informations affichées** :
  - Zone/table concernée (en grand)
  - Nom du client
  - Montant
  - Demande musicale

- **Historique des envois** :
  - Nom, montant, date/heure
  - Actualisation manuelle
  - Bouton "Clear" pour vider l'historique

### 📦 Gestion du Stock (`/stock`)

- **Interface 2 colonnes** :
  - Colonne gauche : liste des catégories (Vodka, Champagne, Whisky, etc.)
  - Colonne droite : marques de la catégorie sélectionnée

- **CRUD complet** :
  - ➕ Ajouter/supprimer des catégories
  - ➕ Ajouter/modifier/supprimer des marques
  - 🔢 Ajuster les quantités (−1, +1, −5, +5)
  - 🔍 Recherche en temps réel

- **Persistance** :
  - Sauvegarde automatique en base SQLite
  - Mémorisation de la catégorie active (localStorage)

### 🔐 Sécurité d'accès

- Code PIN à 4 chiffres pour accéder aux postes
- Clavier numérique tactile
- Vérification côté serveur
- Session mémorisée (localStorage)

---

## 🏗️ Architecture

### Stack technique

**Backend :**
```
Flask 3.0.3          → Framework web Python
Flask-SocketIO 5.3.6 → Communication temps réel
SQLAlchemy 2.0.45    → ORM base de données
Eventlet 0.36.1      → Serveur asynchrone
SQLite               → Base de données légère
```

**Frontend :**
```
Tailwind CSS (CDN)   → Framework CSS utilitaire
Socket.IO Client     → Client WebSocket
Vanilla JavaScript   → Pas de framework JS
```

### Base de données (SQLite)

#### Table `categories`
| Colonne | Type    | Description              |
|---------|---------|--------------------------|
| id      | Integer | Clé primaire             |
| name    | String  | Nom (unique)             |

#### Table `stock_items`
| Colonne     | Type    | Description                    |
|-------------|---------|--------------------------------|
| id          | Integer | Clé primaire                   |
| category_id | Integer | FK vers categories             |
| name        | String  | Nom de la marque               |
| qty         | Integer | Quantité en stock              |

Contrainte : `UNIQUE(category_id, name)`

#### Table `bottle_requests`
| Colonne         | Type     | Description                      |
|-----------------|----------|----------------------------------|
| id              | String   | UUID                             |
| table_name      | String   | Zone/table                       |
| person_name     | String   | Nom client (nullable)            |
| amount          | String   | Montant (nullable)               |
| music_requested | Integer  | 0 ou 1                           |
| music_text      | String   | Texte demande musicale (nullable)|
| status          | String   | pending / acknowledged           |
| created_at      | DateTime | Date de création                 |
| ack_at          | DateTime | Date d'acquittement (nullable)   |

---

## 🚀 Installation

### Prérequis

- Python 3.8 ou supérieur
- pip (gestionnaire de paquets Python)

### Étapes

```powershell
# 1. Cloner ou télécharger le projet
cd C:\Users\votre-nom\Desktop\bottle-alert

# 2. Créer un environnement virtuel
python -m venv .venv

# 3. Activer l'environnement virtuel
.\.venv\Scripts\Activate.ps1

# 4. Installer les dépendances
pip install Flask==3.0.3 Flask-SocketIO==5.3.6 SQLAlchemy==2.0.45 eventlet==0.36.1

# 5. Lancer l'application
python app.py
```

L'application sera accessible sur : **http://localhost:5000**

---

## 💻 Utilisation

### 1️⃣ Accéder à l'application

Ouvrez votre navigateur et allez sur `http://localhost:5000`

### 2️⃣ Choisir un poste

- Cliquez sur **"Poste BAR"** ou **"Poste DJ"**
- Entrez le code PIN (par défaut : **1234**)
- Vous serez redirigé vers l'interface correspondante

### 3️⃣ Workflow Bar → DJ

**Côté Bar :**
1. Cliquez sur une zone (ex : "VIP")
2. Remplissez le formulaire (nom, montant, musique)
3. Cliquez sur "Envoyer au DJ"
4. Attendez la confirmation visuelle (overlay vert ✅)

**Côté DJ :**
1. Recevez l'alerte plein écran (flash + son + vibrations)
2. Consultez les détails (zone, nom, montant, musique)
3. Cliquez sur "OK" pour confirmer
4. Le bar reçoit la confirmation instantanément

### 4️⃣ Gérer le stock

1. Allez sur `/stock` depuis le menu
2. **Ajouter une catégorie** : cliquez "+ Ajouter", entrez le nom (ex : "Rhum")
3. **Ajouter une marque** : sélectionnez la catégorie, entrez la marque et la quantité
4. **Ajuster les quantités** : utilisez les boutons −1, +1, −5, +5
5. **Rechercher** : tapez dans la barre de recherche pour filtrer

### 5️⃣ Consulter l'historique (DJ)

- L'historique s'affiche automatiquement en bas de la page DJ
- **Actualiser** : cliquez "Actualiser" pour rafraîchir
- **Clear** : cliquez "Clear" pour vider l'historique (avec confirmation)

---

## ⚙️ Configuration

### Modifier le code PIN

Éditez `app.py` ligne 16 :

```python
APP_PIN = "1234"  # Changez ici
```

### Modifier la clé secrète (IMPORTANT en production)

Éditez `app.py` ligne 14 :

```python
app.config["SECRET_KEY"] = "votre-clé-secrète-longue-et-complexe"
```

### Changer le port d'écoute

Éditez `app.py` ligne 425 :

```python
socketio.run(app, host="0.0.0.0", port=5000, debug=True)
```

### Désactiver le mode debug (en production)

```python
socketio.run(app, host="0.0.0.0", port=5000, debug=False)
```

---

## 📁 Structure du projet

```
bottle-alert/
├── app.py                  # Application Flask principale
├── data.db                 # Base de données SQLite
├── requirements.txt        # Dépendances Python
├── README.md               # Ce fichier
├── .venv/                  # Environnement virtuel (à ignorer)
├── static/                 # Assets statiques (vide actuellement)
└── templates/              # Templates HTML Jinja2
    ├── base.html           # Template de base
    ├── index.html          # Page d'accueil (sélection poste)
    ├── bar.html            # Interface poste Bar
    ├── dj.html             # Interface poste DJ
    ├── stock.html          # Gestion du stock
    └── stock_fx.html       # (fichier non utilisé)
```

---

## 📡 API WebSocket

### Événements émis par le client

#### Système
```javascript
socket.emit("join_role", { role: "bar" | "dj" })
```

#### Envoi de bouteille
```javascript
// Bar → Serveur
socket.emit("bar_send_request", {
  table: "VIP",
  name: "Kevin",
  amount: "180€",
  music_requested: true,
  music_text: "Freed From Desire"
})

// DJ → Serveur
socket.emit("dj_ack_request", { id: "uuid-de-la-requete" })
```

#### Historique
```javascript
socket.emit("history_get", { limit: 200 })
socket.emit("history_clear")
```

#### Stock
```javascript
socket.emit("stock_get")
socket.emit("stock_add_category", { category: "Rhum" })
socket.emit("stock_delete_category", { category: "Vodka" })
socket.emit("stock_set_item", { category: "Vodka", name: "Grey Goose", qty: 6 })
socket.emit("stock_adjust_item", { category: "Vodka", name: "Grey Goose", delta: -1 })
socket.emit("stock_delete_item", { category: "Vodka", name: "Grey Goose" })
```

### Événements reçus par le client

```javascript
// DJ reçoit une nouvelle requête
socket.on("dj_new_request", (data) => {
  // data: { id, table, name, amount, music_requested, music_text, status, created_at }
})

// Bar reçoit l'acquittement du DJ
socket.on("bar_request_ack", (data) => {
  // data: { id, table }
})

// Réception de l'état du stock
socket.on("stock_state", (data) => {
  // data: { categories: [], items: {} }
})

// Réception de l'historique
socket.on("history_state", (data) => {
  // data: { items: [] }
})
```

---

## 🔐 Sécurité

### ⚠️ Points d'attention

**EN L'ÉTAT, CETTE APPLICATION N'EST PAS PRÊTE POUR LA PRODUCTION.**

**Vulnérabilités identifiées :**

1. **SECRET_KEY faible** : `"change-me"` → facilement devinable
2. **PIN en dur** : stocké dans le code source
3. **CORS permissif** : `cors_allowed_origins="*"` → accepte toutes les origines
4. **Pas de rate limiting** : bruteforce du PIN possible
5. **SQLite** : non adapté pour haute concurrence
6. **Pas de HTTPS** : données non chiffrées en transit
7. **Pas d'authentification forte** : PIN 4 chiffres facilement devinable

### ✅ Recommandations pour la production

```python
# 1. Variables d'environnement
import os
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
APP_PIN = os.environ.get("APP_PIN")

# 2. HTTPS obligatoire
# Utiliser un reverse proxy (nginx, Apache)

# 3. CORS restreint
socketio = SocketIO(app, cors_allowed_origins=["https://votredomaine.com"])

# 4. Rate limiting
from flask_limiter import Limiter
limiter = Limiter(app, key_func=lambda: request.remote_addr)

@app.post("/check-pin")
@limiter.limit("5 per minute")
def check_pin():
    # ...

# 5. Base PostgreSQL
engine = create_engine(os.environ.get("DATABASE_URL"))

# 6. Logging
import logging
logging.basicConfig(level=logging.INFO)
```

---

## 🚀 Améliorations futures

### Court terme

- [ ] Nettoyer `requirements.txt` (supprimer dépendances inutilisées)
- [ ] Ajouter variables d'environnement (.env)
- [ ] Implémenter rate limiting sur `/check-pin`
- [ ] Ajouter logs structurés (Winston, Loguru)
- [ ] Tests unitaires (pytest)

### Moyen terme

- [ ] Migration PostgreSQL
- [ ] Cache Redis pour stock temps réel
- [ ] Authentification JWT
- [ ] Interface d'administration
- [ ] Export historique (CSV, PDF)
- [ ] Statistiques (graphiques, KPI)

### Long terme

- [ ] PWA (Progressive Web App) pour installation iPad
- [ ] Mode offline avec synchronisation
- [ ] Notifications push natives
- [ ] Multi-établissements (SaaS)
- [ ] API REST documentée (OpenAPI/Swagger)
- [ ] Déploiement Docker + Kubernetes

---

## 🛠️ Dépannage

### L'application ne démarre pas

```powershell
# Vérifier que l'environnement virtuel est activé
.\.venv\Scripts\Activate.ps1

# Réinstaller les dépendances
pip install --upgrade Flask Flask-SocketIO SQLAlchemy eventlet
```

### Le DJ ne reçoit pas les alertes

1. Vérifier que les deux postes sont connectés (indicateur "Connexion : OK ✅")
2. Ouvrir la console navigateur (F12) et chercher des erreurs
3. Vérifier que le port 5000 n'est pas bloqué par un firewall

### Erreur "Address already in use"

```powershell
# Trouver le processus qui utilise le port 5000
netstat -ano | findstr :5000

# Tuer le processus (remplacer PID par le numéro trouvé)
taskkill /PID <PID> /F
```

### Le stock ne se sauvegarde pas

- Vérifier que `data.db` existe et a les permissions en écriture
- Consulter les logs de l'application pour identifier les erreurs SQL

---

## 📄 Licence

MIT License - Libre d'utilisation, modification et distribution.

---

## 👨‍💻 Auteur

**The Bloom Night Club Development Team**

Pour toute question ou suggestion : contact@thebloom.club

---

## 🙏 Remerciements

- Flask & Socket.IO pour la stack temps réel
- Tailwind CSS pour le design system
- SQLAlchemy pour l'ORM élégant

---

# Bottle Alert

**Description**  
Bottle Alert est une application web développée avec Flask, permettant la gestion et la visualisation des stocks, des salles, et d'autres fonctionnalités liées à la gestion d'un bar ou d'une salle événementielle.

---

## Fonctionnalités

- **Gestion des stocks** : Interface pour gérer les stocks de produits.
- **Gestion des salles** : Visualisation et gestion des plans de salle.
- **Sockets en temps réel** : Utilisation de Flask-SocketIO pour des mises à jour en temps réel.
- **Sécurité** : Utilisation de clés secrètes et de variables d'environnement pour sécuriser l'application.

---

## Structure du Projet

### Fichiers principaux

- **app.py** : Contient la logique principale de l'application Flask.
- **requirements.txt** : Liste des dépendances nécessaires pour exécuter le projet.

### Répertoires

- **templates/** : Contient les fichiers HTML pour les différentes pages de l'application.
  - `admin.html` : Interface d'administration.
  - `bar.html` : Gestion des bars.
  - `base.html` : Template de base pour les autres pages.
  - `dj.html` : Page dédiée aux DJs.
  - `index.html` : Page d'accueil.
  - `salle.html` : Gestion des salles.
  - `stock.html` : Gestion des stocks.
  - `stock_fx.html` : Gestion avancée des stocks.
- **static/assets/** : Contient les ressources statiques comme les images.
  - `plan-salle.jpg` : Plan de salle utilisé dans l'application.

---

## Installation

1. Clonez le dépôt :
   ```bash
   git clone <url-du-repo>
   cd bottle-alert
   ```

2. Installez les dépendances :
   ```bash
   pip install -r requirements.txt
   ```

3. Configurez les variables d'environnement :
   - Créez un fichier `.env` à la racine du projet.
   - Ajoutez les variables suivantes :
     ```
     SECRET_KEY=<votre_clé_secrète>
     APP_PIN=<votre_code_pin>
     ```

4. Lancez l'application :
   ```bash
   python app.py
   ```

5. Accédez à l'application dans votre navigateur à l'adresse : `http://127.0.0.1:5000`.

---

## Technologies Utilisées

- **Backend** : Flask, Flask-SocketIO
- **Frontend** : HTML, CSS (via les templates Jinja2)
- **Base de données** : SQLAlchemy
- **Autres** :
  - `eventlet` pour la gestion des sockets.
  - `dotenv` pour la gestion des variables d'environnement.

---

## Dépendances

Les principales dépendances sont listées dans [requirements.txt](requirements.txt). Voici quelques-unes des plus importantes :

- Flask==3.0.3
- Flask-SocketIO==5.3.6
- SQLAlchemy
- eventlet
- python-dotenv

---

## Contribution

1. Forkez le projet.
2. Créez une branche pour votre fonctionnalité :
   ```bash
   git checkout -b ma-fonctionnalite
   ```
3. Faites vos modifications et soumettez une Pull Request.

---

## Auteur

Développé par **[Votre Nom ou Organisation]**.

---

**Bon service ! 🍾✨**
