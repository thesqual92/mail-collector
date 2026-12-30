# Raspberry Pi Mail Collector

Collecteur de nouveaux courriels depuis plusieurs boîtes IMAP (Free.fr, Orange.fr, etc.) vers une boîte Gmail à l'aide de l'API Gmail.

> Projet personnel pour Raspberry Pi / Debian. Le dépôt ne contient **aucun mot de passe, jeton OAuth ni identifiant réel**.

## Fonctionnalités

- Plusieurs comptes IMAP configurables dans un seul fichier JSON.
- Connexion IMAP sécurisée en TLS.
- Lecture de la boîte `INBOX` en mode lecture seule.
- Récupération des nouveaux messages uniquement après l'initialisation du compte.
- Import des messages et pièces jointes dans Gmail via l'API Gmail.
- Application d'une étiquette Gmail correspondant à l'adresse source.
- Suivi des UID IMAP dans SQLite.
- Exécution périodique avec un timer systemd.

## Fonctionnement « nouveaux messages uniquement »

Au premier passage pour un compte, le programme enregistre l'UID courant le plus récent et ignore les messages déjà présents. Les imports commencent lors des passages suivants.

Lorsqu'un compte est ajouté plus tard, son premier passage établit également une position initiale : son ancien courrier n'est pas importé.

Si le serveur change son `UIDVALIDITY`, le programme réinitialise la position de ce compte et ignore les messages déjà présents afin d'éviter une réimportation massive.

## Prérequis

- Raspberry Pi sous Debian 12/13 ou distribution Linux compatible.
- Python 3 et `python3-venv`.
- Accès IMAP activé sur chaque compte source.
- Compte Gmail et projet Google Cloud avec l'API Gmail activée.
- Client OAuth de type **Desktop app**.

## Installation

Exemple d'installation sous `/opt/mailcollector` :

```bash
sudo apt update
sudo apt install -y python3 python3-venv ca-certificates
sudo useradd --system --home-dir /var/lib/mailcollector \
  --create-home --shell /usr/sbin/nologin mailcollector

sudo mkdir -p /opt/mailcollector /etc/mailcollector \
  /var/lib/mailcollector /var/log/mailcollector
sudo chown mailcollector:mailcollector \
  /var/lib/mailcollector /var/log/mailcollector
sudo chmod 750 /etc/mailcollector

sudo python3 -m venv /opt/mailcollector/venv
sudo /opt/mailcollector/venv/bin/pip install -r requirements.txt
```

Copier `collector.py` dans `/opt/mailcollector/`, puis :

```bash
sudo chown root:mailcollector /opt/mailcollector/collector.py
sudo chmod 750 /opt/mailcollector/collector.py
```

## Configuration des comptes IMAP

Copier `examples/accounts.example.json` vers `/etc/mailcollector/accounts.json`, puis remplacer les valeurs d'exemple localement :

```bash
sudo cp examples/accounts.example.json /etc/mailcollector/accounts.json
sudo nano /etc/mailcollector/accounts.json
sudo chown root:mailcollector /etc/mailcollector/accounts.json
sudo chmod 640 /etc/mailcollector/accounts.json
```

Exemple de structure :

```json
{
  "accounts": [
    {
      "id": "free1",
      "provider": "free",
      "enabled": true,
      "email": "adresse@example.net",
      "host": "imap.free.fr",
      "port": 993,
      "password": "MOT_DE_PASSE"
    }
  ]
}
```

Pour Orange, utiliser `imap.orange.fr` et le port `993`. Chaque compte doit avoir un `id` unique. Jusqu'à dix comptes peuvent être configurés ; il suffit d'ajouter des objets dans le tableau `accounts`.

Les mots de passe contenant `"` ou `\\` doivent être échappés selon la syntaxe JSON. Ne jamais publier le fichier réel.

## Autorisation Gmail

1. Activer l'API Gmail dans le projet Google Cloud associé au client OAuth.
2. Créer/télécharger un client OAuth de type Desktop app.
3. Copier le fichier téléchargé sous `/etc/mailcollector/credentials.json`.
4. Protéger ce fichier :

```bash
sudo chown root:mailcollector /etc/mailcollector/credentials.json
sudo chmod 640 /etc/mailcollector/credentials.json
```

5. Placer `authorize_gmail.py` dans `/opt/mailcollector/`, puis lancer une seule fois :

```bash
sudo -u mailcollector /opt/mailcollector/venv/bin/python \
  /opt/mailcollector/authorize_gmail.py
```

Le jeton est enregistré dans `/var/lib/mailcollector/gmail_token.json`. Le fichier doit appartenir à `mailcollector` et être en mode `600`.

Le flux OAuth nécessite un navigateur et un tunnel SSH local vers le Raspberry Pi (port 8080), selon l'environnement d'administration utilisé.

## Initialisation et lancement

**Ne pas lancer le timer avant d'avoir vérifié la configuration.**

Premier lancement manuel :

```bash
sudo -u mailcollector /opt/mailcollector/venv/bin/python \
  /opt/mailcollector/collector.py
```

Ce premier passage initialise les UID et ignore l'ancien courrier des comptes. Vérifier les journaux avant d'activer le timer.

Installer les unités :

```bash
sudo cp systemd/mailcollector.service /etc/systemd/system/
sudo cp systemd/mailcollector.timer /etc/systemd/system/
sudo systemctl daemon-reload
```

Activer la synchronisation périodique :

```bash
sudo systemctl enable --now mailcollector.timer
```

Contrôler :

```bash
systemctl status mailcollector.timer --no-pager
sudo journalctl -u mailcollector.service -n 50 --no-pager
```

Arrêter la synchronisation :

```bash
sudo systemctl disable --now mailcollector.timer
```

## Données et sécurité

- `accounts.json`, `credentials.json` et `gmail_token.json` sont des fichiers secrets : ne pas les versionner.
- La base SQLite est stockée dans `/var/lib/mailcollector/state.sqlite3`.
- Le collecteur lit `INBOX` avec `readonly=True` et `BODY.PEEK[]` : il ne marque pas les messages comme lus et ne les supprime pas côté source.
- Le comportement actuel conserve les messages sur les serveurs Free/Orange.
- Le programme n'envoie pas de courriel à des destinataires ; il importe les messages dans la boîte Gmail autorisée.

## Limites à connaître

- La synchronisation concerne uniquement le dossier `INBOX`, pas les autres dossiers IMAP.
- La déduplication s'appuie sur le suivi local des UID. Une panne exactement après l'import Gmail mais avant l'enregistrement de l'UID dans SQLite peut, dans certains cas, provoquer un doublon lors d'une nouvelle tentative. Pour une utilisation critique, ajouter une stratégie d'idempotence/reprise et des tests de panne avant déploiement.
- Tester d'abord avec des comptes non critiques et surveiller les journaux.
- Le projet n'a pas encore été audité pour un usage professionnel ou à haute disponibilité.

## Structure du dépôt

```text
.
├── README.md
├── collector.py
├── authorize_gmail.py
├── requirements.txt
├── .gitignore
├── examples/
│   └── accounts.example.json
└── systemd/
    ├── mailcollector.service
    └── mailcollector.timer
```
