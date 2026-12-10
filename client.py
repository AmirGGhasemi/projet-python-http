"""
client.py
=========
Client HTTP minimal : il télécharge un fichier depuis un serveur HTTP
standard (httpd d'Apache dans Docker) ou depuis notre serveur (serveur.py).

Utilisation :
    python3 client.py hote port chemin [destination]
Exemples :
    python3 client.py localhost 8080 /test.txt
    python3 client.py localhost 8000 /exemple.txt copie.txt

Par défaut, le fichier est enregistré dans le dossier "telechargements/".

Diagramme correspondant : D2 (télécharger un fichier).

Étape 2 : ClientHTTP sait aussi
  - demander la taille d'un fichier (requête HEAD)   -> taille_fichier()
  - télécharger un seul bloc du fichier (en-tête Range) -> telecharger_bloc()
Ces deux méthodes sont utilisées par client_parallele.py.
"""

import io
import os
import socket
import sys

from http_commun import ConnexionHTTP, ErreurHTTP, ReponseHTTP, RequeteHTTP


class ErreurTelechargement(Exception):
    """Le téléchargement a échoué (serveur injoignable, erreur 404...)."""

    def __init__(self, raison):
        super().__init__(raison)
        self.raison = raison


class ClientHTTP:
    """Client qui télécharge un fichier avec une requête GET."""

    def __init__(self, hote, port, delai=10.0):
        self.hote = hote    # ex : "localhost"
        self.port = port    # ex : 8080
        self.delai = delai  # secondes d'attente max avant d'abandonner

    # ------------------------------------------------------------------
    # Méthode publique
    # ------------------------------------------------------------------

    def telecharger(self, chemin, destination):
        """Télécharge `chemin` (ex : "/test.txt") dans le fichier `destination`.

        Lève ErreurTelechargement en cas de problème.
        """
        # 1) Connexion TCP au serveur
        connexion = self._ouvrir_connexion()
        try:
            # 2) Envoi de la requête GET
            self._envoyer_requete(connexion, chemin)

            # 3) Lecture de la ligne de statut et des en-têtes
            reponse = self._recevoir_reponse(connexion)
            if reponse.code != 200:
                raise ErreurTelechargement(
                    "code d'erreur reçu : " + str(reponse.code) + " " + reponse.raison)

            # 4) Combien d'octets attendre ?
            taille = reponse.taille_corps()
            if taille < 0:
                raise ErreurTelechargement("en-tête Content-Length absent")

            # 5) Lecture du corps et écriture sur le disque
            recus = self._ecrire_fichier(connexion, taille, destination)
            if recus < taille:
                raise ErreurTelechargement(
                    "connexion interrompue (" + str(recus) + "/" + str(taille) + " octets)")

            print("Téléchargement terminé :", destination, "(" + str(recus) + " octets)")

        except ErreurHTTP:
            # La réponse du serveur ne respecte pas le format HTTP.
            raise ErreurTelechargement("réponse HTTP invalide")
        except OSError:
            # Délai dépassé (timeout) ou connexion coupée par le serveur
            # (ConnectionResetError...) : ce sont toutes des OSError.
            raise ErreurTelechargement("connexion perdue avec le serveur")
        finally:
            # 6) Dans tous les cas, on ferme la connexion.
            connexion.fermer()

    # ------------------------------------------------------------------
    # Étape 2 : taille du fichier et téléchargement d'un bloc
    # ------------------------------------------------------------------

    def taille_fichier(self, chemin):
        """Demande la taille du fichier au serveur, sans le télécharger.

        On envoie une requête HEAD : le serveur répond avec les mêmes
        en-têtes que pour un GET (dont Content-Length), mais sans le corps.
        """
        connexion = self._ouvrir_connexion()
        try:
            self._envoyer_requete(connexion, chemin, "HEAD")
            reponse = self._recevoir_reponse(connexion)
            if reponse.code != 200:
                raise ErreurTelechargement(
                    "code d'erreur reçu : " + str(reponse.code) + " " + reponse.raison)

            taille = reponse.taille_corps()
            if taille < 0:
                raise ErreurTelechargement("en-tête Content-Length absent")
            return taille

        except ErreurHTTP:
            raise ErreurTelechargement("réponse HTTP invalide")
        except OSError:
            # Délai dépassé (timeout) ou connexion coupée par le serveur
            # (ConnectionResetError...) : ce sont toutes des OSError.
            raise ErreurTelechargement("connexion perdue avec le serveur")
        finally:
            connexion.fermer()

    def telecharger_bloc(self, chemin, debut, fin):
        """Télécharge seulement les octets debut..fin (inclus) du fichier.

        Renvoie les octets reçus (bytes).
        Ex : telecharger_bloc("/gros.bin", 0, 4095) -> les 4096 premiers octets.
        """
        connexion = self._ouvrir_connexion()
        try:
            # 1) GET avec l'en-tête Range : "bytes=0-4095"
            plage = "bytes=" + str(debut) + "-" + str(fin)
            self._envoyer_requete(connexion, chemin, "GET", {"Range": plage})

            # 2) Le serveur doit répondre 206 Partial Content
            reponse = self._recevoir_reponse(connexion)
            if reponse.code != 206:
                # Un serveur qui ne gère pas Range répond 200 avec TOUT le fichier
                raise ErreurTelechargement(
                    "réponse " + str(reponse.code) + " au lieu de 206 (Range non géré ?)")

            # 3) Vérifier qu'on reçoit bien la plage demandée
            #    Content-Range attendu : "bytes 0-4095/<taille totale>"
            content_range = reponse.entetes.get("content-range", "")
            if not content_range.startswith("bytes " + str(debut) + "-" + str(fin) + "/"):
                raise ErreurTelechargement("mauvaise plage reçue : " + content_range)

            # 4) Lire le corps dans la mémoire (un bloc = petit)
            attendu = fin - debut + 1
            memoire = io.BytesIO()   # se comporte comme un fichier, mais en mémoire
            recus = connexion.lire_corps(attendu, memoire)
            if recus < attendu:
                raise ErreurTelechargement("connexion interrompue pendant un bloc")
            return memoire.getvalue()

        except ErreurHTTP:
            raise ErreurTelechargement("réponse HTTP invalide")
        except OSError:
            # Délai dépassé (timeout) ou connexion coupée par le serveur
            # (ConnectionResetError...) : ce sont toutes des OSError.
            raise ErreurTelechargement("connexion perdue avec le serveur")
        finally:
            connexion.fermer()

    # ------------------------------------------------------------------
    # Méthodes privées
    # ------------------------------------------------------------------

    def _ouvrir_connexion(self):
        """Ouvre la connexion TCP vers le serveur."""
        try:
            # create_connection() = créer la socket + connect((hote, port))
            sock = socket.create_connection((self.hote, self.port), timeout=self.delai)
        except OSError:
            # ConnectionRefusedError, timeout, nom d'hôte inconnu...
            # sont toutes des sous-classes de OSError.
            raise ErreurTelechargement("serveur injoignable")
        return ConnexionHTTP(sock, (self.hote, self.port))

    def _envoyer_requete(self, connexion, chemin, methode="GET", entetes_en_plus=None):
        """Construit et envoie la requête (GET par défaut).

        entetes_en_plus : en-têtes à ajouter, ex : {"Range": "bytes=0-4095"} (étape 2).
        """
        entetes = {
            "Host": self.hote + ":" + str(self.port),  # obligatoire en HTTP/1.1
            "User-Agent": "ClientHTTP-Projet/1.0",      # qui fait la requête
            "Connection": "close",  # le serveur fermera après la réponse
        }
        if entetes_en_plus:
            entetes.update(entetes_en_plus)   # ajoute les en-têtes en plus
        requete = RequeteHTTP(methode, chemin, entetes)
        connexion.envoyer(requete.vers_octets())

    def _recevoir_reponse(self, connexion):
        """Lit les en-têtes de la réponse et les transforme en ReponseHTTP."""
        octets = connexion.lire_entetes()
        return ReponseHTTP.depuis_octets(octets)

    def _ecrire_fichier(self, connexion, taille, destination):
        """Écrit le corps de la réponse dans `destination`.

        Renvoie le nombre d'octets reçus.
        """
        # "wb" = écriture en binaire (marche pour texte, images, PDF...)
        with open(destination, "wb") as fichier:
            return connexion.lire_corps(taille, fichier)


# ----------------------------------------------------------------------
# Programme principal
# ----------------------------------------------------------------------
if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("Utilisation : python3 client.py hote port chemin [destination]")
        print("Exemple     : python3 client.py localhost 8080 /test.txt")
        sys.exit(1)

    hote = sys.argv[1]
    port = int(sys.argv[2])
    chemin = sys.argv[3]

    if len(sys.argv) >= 5:
        destination = sys.argv[4]
    else:
        # Par défaut : telechargements/<nom du fichier>
        os.makedirs("telechargements", exist_ok=True)
        nom = os.path.basename(chemin) or "index.html"
        destination = os.path.join("telechargements", nom)

    client = ClientHTTP(hote, port)
    try:
        client.telecharger(chemin, destination)
    except ErreurTelechargement as e:
        print("Échec du téléchargement :", e.raison)
        sys.exit(1)
