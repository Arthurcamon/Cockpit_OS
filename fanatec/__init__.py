"""
Cockpit OS — serveur Fanatec (Podium DD1).

Modules :
  settings.py  table UNIQUE des 13 réglages (octets, champs .pws, conversions, plages)
  hid_base.py  seul propriétaire du périphérique HID (collection col03)
  profiles.py  lecture des profils .pws et des liaisons voiture -> profil
  resolver.py  identification du profil actif (4 niveaux)
  service.py   boucle de lecture (500 ms) et état diffusé à la page
  router.py    WebSocket /ws/fanatec (même jeton que le reste de l'app)

SOUS-ÉTAPE A : LECTURE SEULE. Aucune trame d'écriture tuning n'existe dans ce
module ; hid_base.send_report() n'accepte que les 4 trames de lecture/identité
validées par le spike (fanatec_spike/), dont la logique est reprise ici.
"""
