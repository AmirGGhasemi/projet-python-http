# Tests des étapes 1 et 2

Ce document liste les tests à faire pour vérifier le client et le serveur,
avec le résultat attendu pour chacun. Toutes les commandes se lancent
**depuis le dossier du repo** (`projet-python-http/`).

- **Étape 1** (téléchargement HTTP) : tests 1 à 5. Il faut **deux terminaux** :
  un pour le serveur, un pour le client.
- **Étape 2** (téléchargement en parallèle) : tests 6 à 9. Il faut **trois
  terminaux** : deux serveurs et un client.

---

## 0. Préparation (une seule fois)

### 0.1 Récupérer le code

```bash
git checkout main
git pull
```

### 0.2 Lancer le serveur Apache (httpd) dans Docker

Le sujet demande que notre client fonctionne avec un **serveur HTTP standard**.
On utilise l'image officielle `httpd` d'Apache.

1. Installer et lancer **Docker Desktop**.
2. Créer un dossier **en dehors du repo** pour les fichiers qu'Apache va servir,
   et y mettre un fichier de test :

   ```bash
   mkdir -p ../public-html
   echo "Bonjour, ceci est un test HTTP" > ../public-html/test.txt
   ```

3. Lancer le conteneur (port 8080 de la machine -> port 80 d'Apache) :

   ```bash
   docker run -dit --name serveur-httpd -p 8080:80 -v "$(cd ../public-html && pwd)":/usr/local/apache2/htdocs/ httpd:2.4
   ```

   > Attention : n'exposez **que** ce dossier dédié, jamais votre dossier personnel.

4. Vérifier : ouvrir `http://localhost:8080/` dans un navigateur, on doit voir `test.txt`.

Commandes utiles : `docker stop serveur-httpd`, `docker start serveur-httpd`,
`docker logs -f serveur-httpd` (affiche les requêtes reçues).

---

## Test 1 : notre client contre httpd (Apache)

| # | Commande | Résultat attendu |
|---|----------|------------------|
| 1.1 | `python3 client.py localhost 8080 /test.txt` | `Téléchargement terminé : telechargements/test.txt (31 octets)` |
| 1.2 | `cat telechargements/test.txt` | `Bonjour, ceci est un test HTTP` |
| 1.3 | `python3 client.py localhost 8080 /nexistepas.txt` | `Échec du téléchargement : code d'erreur reçu : 404 Not Found` |
| 1.4 | `python3 client.py localhost 8999 /test.txt` (port où rien n'écoute) | `Échec du téléchargement : serveur injoignable` |

Ce que ça prouve : le client sait parler à un vrai serveur HTTP, et il gère
les cas d'erreur du diagramme D2 (404, serveur injoignable).

---

## Test 2 : notre serveur avec un navigateur

**Terminal 1** : lancer le serveur (il reste bloqué tant qu'il tourne, c'est normal) :

```bash
python3 serveur.py 8000 partage
```

Résultat attendu :

```
Serveur en écoute sur le port 8000 - dossier partagé : .../projet-python-http/partage
Ctrl + C pour arrêter.
```

Dans le **navigateur** (Safari, Chrome...) :

| # | URL | Résultat attendu |
|---|-----|------------------|
| 2.1 | `http://localhost:8000/` | Page « Notre serveur HTTP fonctionne » avec un lien |
| 2.2 | `http://localhost:8000/exemple.txt` | Le texte « Bonjour ! Ce fichier est servi par notre serveur Python. » |
| 2.3 | `http://localhost:8000/nimportequoi` | Page « 404 Not Found » |
| 2.4 | Copier une image ou un PDF dans `partage/`, puis l'ouvrir via `http://localhost:8000/<nom du fichier>` | Le navigateur affiche l'image ou le PDF |

Dans le terminal 1, chaque requête s'affiche, par exemple :

```
127.0.0.1 -> GET /exemple.txt
127.0.0.1 -> GET /nimportequoi
   erreur 404
```

> Le navigateur demande aussi souvent `/favicon.ico` (l'icône de l'onglet) :
> une erreur 404 sur ce fichier est normale.

Ce que ça prouve : notre serveur est compatible avec un navigateur web (diagramme D5).

---

## Test 3 : notre client contre notre serveur

Laisser le serveur tourner dans le terminal 1. Dans le **terminal 2** :

| # | Commande | Résultat attendu |
|---|----------|------------------|
| 3.1 | `python3 client.py localhost 8000 /exemple.txt` | `Téléchargement terminé : telechargements/exemple.txt (57 octets)` |
| 3.2 | `head -c 5000000 /dev/urandom > partage/gros.bin` | (crée un fichier aléatoire de 5 Mo) |
| 3.3 | `python3 client.py localhost 8000 /gros.bin` | `Téléchargement terminé : telechargements/gros.bin (5000000 octets)` |
| 3.4 | `cmp partage/gros.bin telechargements/gros.bin && echo "IDENTIQUE"` | `IDENTIQUE` |

> Après le test, supprimer `partage/gros.bin` pour ne pas le commiter :
> `rm partage/gros.bin`

Ce que ça prouve : un gros fichier binaire arrive **intact**, octet par octet
(lecture par blocs et gestion du tampon correctes).

---

## Test 4 : les erreurs du serveur (avec curl)

Le serveur tourne toujours dans le terminal 1. Dans le **terminal 2** :

| # | Commande | Résultat attendu (1re ligne) |
|---|----------|------------------------------|
| 4.1 | `curl -i http://localhost:8000/exemple.txt` | `HTTP/1.1 200 OK` + en-têtes `Content-Type`, `Content-Length: 57` |
| 4.2 | `curl -i -X POST http://localhost:8000/exemple.txt` | `HTTP/1.1 405 Method Not Allowed` |
| 4.3 | `curl -i --path-as-is http://localhost:8000/../serveur.py` | `HTTP/1.1 400 Bad Request` (interdit de sortir du dossier partagé) |
| 4.4 | `printf 'BONJOUR\r\n\r\n' \| nc localhost 8000` | `HTTP/1.1 400 Bad Request` (requête mal formée) |
| 4.5 | `curl -i http://localhost:8000/absent.txt` | `HTTP/1.1 404 Not Found` |

Ce que ça prouve : toutes les branches d'erreur du diagramme D5 (400, 404, 405)
fonctionnent, ainsi que la protection contre l'accès à des fichiers hors du dossier partagé.

---

## Test 5 : démarrage et arrêt du serveur

| # | Action | Résultat attendu |
|---|--------|------------------|
| 5.1 | Dans le terminal 1, appuyer sur **Ctrl + C** | `Serveur arrêté.` (diagramme D4) |
| 5.2 | `python3 serveur.py 8080 partage` (port déjà pris par httpd) | `Erreur : port 8080 indisponible : [Errno ...] Address already in use` (48 sur macOS, 98 sur Linux) |
| 5.3 | `python3 serveur.py 8000 dossier_absent` | `Erreur : dossier introuvable : dossier_absent` |

Ce que ça prouve : les cas d'erreur au démarrage du diagramme D3 sont gérés.

---

# Étape 2 : téléchargement en parallèle

## Préparation de l'étape 2

**Terminal 1** et **terminal 2** : lancer deux serveurs qui partagent le même dossier.

```bash
python3 serveur.py 8000 partage
```

```bash
python3 serveur.py 8001 partage
```

Créer un fichier de test de 5 Mo dans `partage/` (dans un **troisième terminal**) :

```bash
head -c 5000000 /dev/urandom > partage/gros.bin
```

Pour qu'Apache participe aussi, copier **le même fichier** dans le dossier
servi par Docker (voir la préparation 0.2) :

```bash
cp partage/gros.bin ../public-html/gros.bin
```

> Tous les serveurs doivent avoir **exactement le même fichier** au même chemin,
> sinon le fichier reconstitué serait un mélange de deux fichiers différents.

---

## Test 6 : l'en-tête Range (avec curl)

Dans le **terminal 3** :

| # | Commande | Résultat attendu |
|---|----------|------------------|
| 6.1 | `curl -I http://localhost:8000/gros.bin` | `HTTP/1.1 200 OK`, `Content-Length: 5000000`, `Accept-Ranges: bytes`, et **pas de corps** (requête HEAD) |
| 6.2 | `curl -i -r 0-9 http://localhost:8000/exemple.txt` | `HTTP/1.1 206 Partial Content`, `Content-Length: 10`, `Content-Range: bytes 0-9/57`, corps : `Bonjour ! ` |
| 6.3 | `curl -i -r 50- http://localhost:8000/exemple.txt` | `206`, `Content-Range: bytes 50-56/57` (jusqu'à la fin du fichier) |
| 6.4 | `curl -i -r 40-9999 http://localhost:8000/exemple.txt` | `206`, `Content-Range: bytes 40-56/57` (fin ramenée au dernier octet) |
| 6.5 | `curl -i -r 1000-2000 http://localhost:8000/exemple.txt` | `HTTP/1.1 416 Range Not Satisfiable` (plage hors du fichier) |
| 6.6 | `curl -i -r -5 http://localhost:8000/exemple.txt` | `HTTP/1.1 200 OK` + tout le fichier (forme non gérée : la norme permet d'ignorer Range) |
| 6.7 | `curl -i -r 0-9 http://localhost:8080/test.txt` | Apache : `206`, `Content-Range: bytes 0-9/31`. Notre serveur se comporte comme Apache. |

Dans le terminal 1, la plage demandée s'affiche, par exemple :

```
127.0.0.1 -> GET /exemple.txt bytes=0-9
```

Ce que ça prouve : notre serveur sait envoyer n'importe quel bloc d'un fichier.

---

## Test 7 : téléchargement depuis plusieurs serveurs

| # | Commande | Résultat attendu |
|---|----------|------------------|
| 7.1 | `python3 client_parallele.py /gros.bin localhost:8000 localhost:8001` | voir ci-dessous |
| 7.2 | `cmp partage/gros.bin telechargements/gros.bin && echo "IDENTIQUE"` | `IDENTIQUE` |
| 7.3 | `python3 client_parallele.py /gros.bin localhost:8080 localhost:8000 localhost:8001` (Apache + nos 2 serveurs) | Comme 7.1, avec 3 serveurs dans le résumé |
| 7.4 | `cmp partage/gros.bin telechargements/gros.bin && echo "IDENTIQUE"` | `IDENTIQUE` |
| 7.5 | `python3 client_parallele.py /exemple.txt localhost:8000 localhost:8001` | `1 blocs` : un petit fichier tient dans un seul bloc |

Résultat attendu pour 7.1 (les nombres de blocs par serveur changent à chaque fois) :

```
Fichier : /gros.bin - 5000000 octets - 1221 blocs de 4096 octets
Téléchargement terminé : telechargements/gros.bin
   localhost:8000 : 611 blocs
   localhost:8001 : 610 blocs
```

Pendant le téléchargement, les terminaux 1 et 2 affichent des requêtes avec des
plages **dans le désordre** (ordre aléatoire) :

```
127.0.0.1 -> GET /gros.bin bytes=3264512-3268607
127.0.0.1 -> GET /gros.bin bytes=860160-864255
```

Ce que ça prouve : le fichier est découpé en blocs de 4 Ko, chaque bloc est
demandé à un serveur, et le fichier reconstitué est **identique** à l'original,
même en mélangeant Apache et notre serveur.

---

## Test 8 : reprise sur erreur

| # | Situation | Commande | Résultat attendu |
|---|-----------|----------|------------------|
| 8.1 | Un serveur de la liste n'existe pas | `python3 client_parallele.py /gros.bin localhost:8000 localhost:8999 localhost:8001` | `localhost:8999 en échec : serveur injoignable -> bloc ... remis dans la file`, puis `Téléchargement terminé`. Le `cmp` donne `IDENTIQUE`. |
| 8.2 | Un serveur n'a pas le fichier | Lancer un 3e serveur sur un dossier vide : `mkdir -p vide && python3 serveur.py 8002 vide`, puis `python3 client_parallele.py /gros.bin localhost:8000 localhost:8002` | `localhost:8002 en échec : réponse 404 au lieu de 206 ... -> bloc ... remis dans la file`, puis `Téléchargement terminé`. |
| 8.3 | Un serveur s'arrête **pendant** le téléchargement | Créer un gros fichier : `head -c 300000000 /dev/urandom > partage/enorme.bin` (300 Mo), lancer `python3 client_parallele.py /enorme.bin localhost:8000 localhost:8001`, puis faire **Ctrl + C dans le terminal 2** (serveur 8001) pendant le téléchargement | `localhost:8001 en échec : connexion perdue avec le serveur -> bloc ... remis dans la file`, le téléchargement continue avec 8000 seul, puis `Téléchargement terminé`. Le `cmp` donne `IDENTIQUE`. |

> Après les tests, supprimer les gros fichiers et le dossier vide :
> `rm -rf partage/gros.bin partage/enorme.bin ../public-html/gros.bin vide`

Ce que ça prouve : si un serveur tombe en panne ou n'a pas le fichier, ses blocs
sont repris par les autres serveurs.

---

## Test 9 : échecs du client parallèle

| # | Commande | Résultat attendu |
|---|----------|------------------|
| 9.1 | `python3 client_parallele.py /absent.bin localhost:8000 localhost:8001` | `ne donne pas la taille : code d'erreur reçu : 404 Not Found` (×2), puis `Échec du téléchargement : aucun serveur ne peut fournir ce fichier` |
| 9.2 | `python3 client_parallele.py /gros.bin localhost:8998 localhost:8999` | `serveur injoignable` (×2), puis `Échec du téléchargement : aucun serveur ne peut fournir ce fichier` |
| 9.3 | Comme le test 8.3, mais avec **un seul** serveur, arrêté pendant le téléchargement | `Échec du téléchargement : blocs manquants : .../... reçus (tous les serveurs sont en panne)` |

---

## Problèmes fréquents

| Problème | Cause / solution |
|----------|------------------|
| `Address already in use` sur le port 8000 | Un ancien serveur tourne encore : Ctrl + C dans son terminal, ou utiliser un autre port (`python3 serveur.py 8001 partage`). |
| Le client vers le port 8080 dit « serveur injoignable » | Le conteneur Docker est arrêté : `docker start serveur-httpd`. |
| `python3: command not found` | Installer Python 3 (sur Windows, la commande est souvent `python` ou `py`). |
| `cmp` ou `nc` introuvable (Windows) | Faire ces tests sous macOS / Linux / WSL, ou les sauter. |

---

## Pour la vidéo de rendu

Enchaîner les tests 1 à 5 dans cet ordre donne une démonstration complète
de l'étape 1 : client contre Apache, serveur dans le navigateur, client contre
notre serveur, gestion des erreurs, puis démarrage et arrêt.

Pour l'étape 2, les tests 6.2, 7.3 (Apache + nos serveurs, avec les terminaux
des serveurs visibles pour montrer les plages dans le désordre) et 8.3 (Ctrl + C
sur un serveur en plein téléchargement) sont les plus parlants.
