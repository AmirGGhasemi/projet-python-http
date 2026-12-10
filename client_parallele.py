"""
client_parallele.py
===================
Étape 2 : téléchargement EN PARALLÈLE depuis plusieurs serveurs.

Principe :
  1. On demande la taille du fichier à un serveur (requête HEAD).
  2. On découpe le fichier en blocs de 4 Ko (4096 octets) numérotés 0, 1, 2...
  3. On mélange les numéros de blocs (ordre ALÉATOIRE) et on les met dans une file.
  4. On lance un "travailleur" (thread) par serveur. Chaque travailleur prend
     le prochain bloc de la file, le télécharge avec l'en-tête Range, et
     l'écrit au bon endroit dans le fichier final.
  5. Si un serveur tombe en panne, son bloc est remis dans la file :
     un autre serveur le téléchargera (reprise sur erreur).

Tous les serveurs doivent avoir LE MÊME fichier, au même chemin.

Utilisation :
    python3 client_parallele.py chemin serveur1 serveur2 ... [-o destination]
Exemple :
    python3 client_parallele.py /gros.bin localhost:8080 localhost:8000 localhost:8001
"""

import os
import queue
import random
import sys
import threading

from client import ClientHTTP, ErreurTelechargement

# Taille d'un bloc, comme proposé dans le sujet (4 Ko).
TAILLE_BLOC = 4096


class TelechargementParallele:
    """Télécharge un fichier par blocs depuis plusieurs serveurs à la fois."""

    def __init__(self, serveurs, chemin, destination, taille_bloc=TAILLE_BLOC):
        self.serveurs = serveurs          # liste de (hote, port)
        self.chemin = chemin              # ex : "/gros.bin"
        self.destination = destination    # fichier à créer sur le disque
        self.taille_bloc = taille_bloc

        # File des numéros de blocs qui restent à télécharger.
        # queue.Queue est faite pour être partagée entre threads.
        self.blocs_a_faire = queue.Queue()

        # Verrou : un seul thread à la fois peut écrire dans le fichier
        # et modifier les compteurs ci-dessous.
        self.verrou = threading.Lock()
        self.nb_blocs = 0      # calculé dans demarrer()
        self.blocs_recus = 0
        self.stats = {}   # "hote:port" -> nombre de blocs envoyés par ce serveur

    def demarrer(self):
        """Lance le téléchargement. Lève ErreurTelechargement si ça échoue."""
        # 1) Taille du fichier
        taille = self._demander_taille()

        # 2) Nombre de blocs (division arrondie au-dessus :
        #    10 000 octets / 4096 = 2,4 -> 3 blocs, le dernier est plus petit)
        self.nb_blocs = (taille + self.taille_bloc - 1) // self.taille_bloc
        print("Fichier :", self.chemin, "-", taille, "octets -", self.nb_blocs, "blocs de",
              self.taille_bloc, "octets")

        # 3) Les numéros de blocs, dans un ordre aléatoire
        numeros = list(range(self.nb_blocs))
        random.shuffle(numeros)
        for numero in numeros:
            self.blocs_a_faire.put(numero)

        # 4) Un fichier de la bonne taille, puis un thread par serveur
        with open(self.destination, "wb") as fichier:
            fichier.truncate(taille)   # réserve la place (rempli de zéros)

            threads = []
            for hote, port in self.serveurs:
                client = ClientHTTP(hote, port)
                t = threading.Thread(target=self._travailleur,
                                     args=(client, taille, fichier))
                t.start()
                threads.append(t)

            # On attend que tous les threads aient fini.
            for t in threads:
                t.join()

        # 5) Vérification : a-t-on reçu tous les blocs ?
        if self.blocs_recus != self.nb_blocs:
            raise ErreurTelechargement(
                "blocs manquants : " + str(self.blocs_recus) + "/" + str(self.nb_blocs)
                + " reçus (tous les serveurs sont en panne)")

        print("Téléchargement terminé :", self.destination)
        for nom, nb in self.stats.items():
            print("  ", nom, ":", nb, "blocs")

    def _demander_taille(self):
        """Demande la taille au premier serveur qui répond."""
        for hote, port in self.serveurs:
            try:
                return ClientHTTP(hote, port).taille_fichier(self.chemin)
            except ErreurTelechargement as e:
                print(hote + ":" + str(port), "ne donne pas la taille :", e.raison)
        raise ErreurTelechargement("aucun serveur ne peut fournir ce fichier")

    def _travailleur(self, client, taille, fichier):
        """Code exécuté par CHAQUE thread (un thread = un serveur).

        Tant que le fichier n'est pas complet : prendre un bloc dans la file,
        le télécharger depuis "son" serveur, l'écrire dans le fichier.
        """
        nom = client.hote + ":" + str(client.port)
        while self.blocs_recus < self.nb_blocs:
            # Prendre le prochain bloc (attente max 0,1 s).
            # Si la file est vide, on ne s'arrête PAS tout de suite : un autre
            # serveur peut tomber en panne et remettre son bloc dans la file.
            try:
                numero = self.blocs_a_faire.get(timeout=0.1)
            except queue.Empty:
                continue

            # Position du bloc dans le fichier (fin incluse).
            # Le dernier bloc peut être plus petit : on s'arrête à taille - 1.
            debut = numero * self.taille_bloc
            fin = min(debut + self.taille_bloc, taille) - 1

            try:
                donnees = client.telecharger_bloc(self.chemin, debut, fin)
            except ErreurTelechargement as e:
                # Reprise sur erreur : on rend le bloc pour qu'un autre serveur
                # le télécharge, et ce thread s'arrête (serveur considéré en panne).
                print(nom, "en échec :", e.raison, "-> bloc", numero, "remis dans la file")
                self.blocs_a_faire.put(numero)
                return

            # Écrire le bloc à sa place. Le verrou évite que deux threads
            # fassent seek() + write() en même temps sur le même fichier.
            with self.verrou:
                fichier.seek(debut)
                fichier.write(donnees)
                self.blocs_recus += 1
                self.stats[nom] = self.stats.get(nom, 0) + 1


# ----------------------------------------------------------------------
# Programme principal
# ----------------------------------------------------------------------
def lire_serveur(texte):
    """ "localhost:8080" -> ("localhost", 8080) """
    hote, port = texte.rsplit(":", 1)
    return hote, int(port)


if __name__ == "__main__":
    arguments = sys.argv[1:]

    # Option "-o destination"
    destination = None
    if "-o" in arguments:
        i = arguments.index("-o")
        destination = arguments[i + 1]
        del arguments[i:i + 2]

    if len(arguments) < 2:
        print("Utilisation : python3 client_parallele.py chemin serveur1 [serveur2 ...] [-o destination]")
        print("Exemple     : python3 client_parallele.py /gros.bin localhost:8080 localhost:8000")
        sys.exit(1)

    chemin = arguments[0]
    serveurs = [lire_serveur(s) for s in arguments[1:]]

    if destination is None:
        # Par défaut : telechargements/<nom du fichier>
        os.makedirs("telechargements", exist_ok=True)
        destination = os.path.join("telechargements", os.path.basename(chemin) or "index.html")

    telechargement = TelechargementParallele(serveurs, chemin, destination)
    try:
        telechargement.demarrer()
    except ErreurTelechargement as e:
        print("Échec du téléchargement :", e.raison)
        sys.exit(1)
