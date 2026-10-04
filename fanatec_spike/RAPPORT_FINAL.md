# Spike Fanatec Podium DD1 - rapport final (2026-09-28)

Objectif : lire puis ecrire les reglages Tuning d'un wheelbase Fanatec Podium DD1 en HID direct depuis
Python (Windows), sans FanaLab. Spike de validation, aucune integration a Cockpit OS.

## 1. Verdict
- **Lecture : validee.** Le rapport tuning est lisible en HID (collection col03), toutes les valeurs testees
  correspondent a FanaLab.
- **Ecriture : validee** sur 14 champs, un cran a la fois, avec relecture et remise a l'etat d'origine.
- **Non valide :** persistance (aucun SAVE envoye), bornes extremes, CBP, octets restants (section 6).
- **La doc communautaire (FanaBridge) est decalee d'un octet en lecture** sur ce firmware ; le format d'ecriture
  de la doc est correct.

## 2. Materiel et environnement
- Podium Wheel Base DD1 : VID 0x0EB7, PID 0x0006. Identify : BaseType 0x06 (PDD1), WheelCode 0x0C (nom non
  resolu, la doc ne donne pas la table code -> nom), pas de module bouton.
- Collections HID : Col01 et Col02 (8 octets, non utilisees), **Col03 (64 octets, usage_page 0x0001 / usage 0x003A)**
  = celle utilisee. Chemin contenant `Col03` (majuscule).
- Python 3.12.10 (winget) + `pip install hidapi` (fournit `import hid`). Ecriture de 64 octets acceptee directement
  (la variante 65 octets n'a jamais servi).
- Sous Windows, `Fanatec.exe` et `FanatecService.exe` sont les processus de l'app Fanatec.

## 3. Protocole mesure
### Lecture
- Requete `FF 03 02 00 ...` (64 octets). Reponse `FF 03 <octets 2..25>` sur l'entree col03.
- **Decalage :** les donnees commencent a l'octet **2** (pas 3) : octet reel = octet doc - 1, et il n'y a pas de devId.
- Rapport systeme (identite) : `FF 08 01 FF`, `FF 08 02`, lecture `FF 08`, puis `FF 08 01 00` (rend l'appareil comme trouve).

### Ecriture
- Trame : `FF 03 00 <octet 2 de la lecture> <lecture[3..62]>` : `write[3] = read[2]`, `write[k] = read[k-1]` pour k >= 4
  (`read[63]` non recopie). Un champ lu a l'octet N s'ecrit a l'octet N+1.
- Aucun accuse : on verifie par relecture. Un WRITE identite (etat inchange) est accepte sans effet.
- SAVE / RESET / TOGGLE / SELECT SETUP (`FF 03 03 / 04 / 06 / 01`) : **jamais envoyes**, interdits par le code.

## 4. Table des octets (lecture)
| Octet | Champ | Encodage | Ecriture testee |
|---|---|---|---|
| 2 | UserSetupIndex (numero de profil) | 2 = ton profil ; change avec le setup | non |
| 3 | SEN (angle de rotation) | int8 : deg = 1270 + 10*v ; **126 = AUTO** | oui (125 -> 124) |
| 4 | FFB (force feedback) | % direct | oui (49 -> 50) |
| 6 | BLI (brake level indicator) | brut (78, 101 observes) | oui (78 -> 79) |
| 7 | FFS (FFB scale) | 0 = Linear, 1 = Peak | oui |
| 10 | FOR | valeur = % / 10 | oui (9 -> 10) |
| 11 | SPR | valeur = % / 10 | oui |
| 12 | DPR | valeur = % / 10 | oui |
| 13 | NDP (natural damper) | % direct | oui |
| 14 | NFR (natural friction) | % direct | oui |
| 15 | BRF (brake force) | brut (26..85 observes) | oui (41 -> 42) |
| 17 | FEI (force effect intensity) | direct (100, 90) ; **91 refuse, 100 accepte** | oui (90 -> 100) |
| 19 | ACP (analogue clutch paddles) | 1 = Clutch bite point, 2 = Clutch/handbrake, 3 = Brake/throttle, 4 = Analogue axes | oui (1 <-> 2) |
| 20 | INT (FFB interpolation filter) | direct | oui (1 <-> 2) |
| 21 | NIN (natural inertia) | % direct | oui |

Inconnus : 5 (constant 0x0A), 8, 9, 16 (souvent egal a BRF), 18, 22 a 25.
FFB : FanaLab affiche la meme valeur que l'octet. Le CBP (clutch bite point) n'a fait bouger **aucun** octet malgre un
changement dans FanaLab (probablement hors de ce rapport).

## 5. Tests d'ecriture realises
| Etape | Contenu | Resultat |
|---|---|---|
| W0 write-plan | Lecture stable x2, backup, trame identite, validateur | OK |
| W1 write-identity | 1 trame = etat lu inchange | PASS (64 octets identiques) |
| W2 write-field INT | 1 -> 2 (puis retour) | PASS, confirme dans FanaLab |
| W3 write-field FFB | 49 -> 50 | PASS |
| Batterie 1 | NDP, NFR, NIN, FOR, SPR, DPR, FEI, BRF, BLI (un cran) puis restauration | PASS apres 2 corrections |
| Batterie 2 | SEN, FFS, ACP puis restauration | PASS |

Chaque etape : relecture, un seul octet modifie, etat final identique a l'etat d'avant.

## 6. Pieges rencontres (a retenir pour une integration)
1. **Rapports perimes** : la file de lecture col03 garde des rapports en attente, ce qui donnait l'illusion d'un delai
   qui augmentait a chaque ecriture (297, 610, 907 ms...). Il faut **vider la file avant chaque lecture**.
2. **hidapi `read(n, 0)` est BLOQUANT** (0 = attente infinie). Utiliser un timeout de 1 ms pour vider.
3. **FEI n'accepte pas n'importe quelle valeur** (91 ignore, 100 accepte) : probable pas de 10, non prouve.
4. **Reglages non ecrits par le spike** modifies pendant les tests (SEN, FFB, FOR, etc.) : voir les logs pour l'etat.
5. **Fausse alerte "l'octet 2 n'a jamais bouge"** : il change avec le profil (2 -> 3 -> 4 -> 5 -> 6).
6. **FanaLab ouverte** pendant une ecriture peut reecrire son etat : la fermer avant.

## 7. Garde-fous en place dans le code
- `send_report()` (fanatec_spike.py) : seul point d'ecriture de lecture/identite, liste blanche de 4 trames.
- `send_tuning_write()` (fanatec_write_spike.py) : seul point d'ecriture tuning ; valide prefixe `FF 03 00`,
  octet 3 = octet 2 de la lecture, tous les octets inchanges sauf le champ autorise, plage et pas maximum, une
  ecriture par execution (batterie : bornee au plan).
- Lecture stable (2 lectures identiques) avant toute ecriture ; backup JSON avant ecriture ; a blanc par defaut ;
  `--execute` + confirmation `ECRIRE` ; refus si entree non interactive ; verrou `WRITE_LOCK` a la premiere anomalie,
  jamais de reparation automatique.
- Liste blanche : INT, FFB, NDP, NFR, NIN, FOR, SPR, DPR, FEI, BRF, BLI, SEN, FFS, ACP (pas max defini par champ).

## 8. Ce qui n'est pas valide
- **Persistance** : aucun SAVE envoye, on ignore si les valeurs survivent a un redemarrage de la base.
- **Bornes** : seul un cran a ete teste par champ ; ni 0/100, ni ecriture de AUTO pour SEN, ni ACP = 3 ou 4.
- **Octets inconnus** et **CBP** : non identifies.
- **Autres reglages FanaLab** hors rapport tuning (pedales, LED, affichage) : non explores.
- Pas de test avec un autre volant ou une autre base.

## 9. Fichiers
- `tools/fanatec_spike/fanatec_spike.py` : list, identify, read, watch (lecture seule).
- `tools/fanatec_spike/fanatec_write_spike.py` : write-plan, write-identity, write-field, write-battery,
  write-battery-restore.
- `tools/fanatec_spike/logs/` : logs horodates, `backup_*.json`, `battery_state_restored_*.json`. Ne pas supprimer.

## 10. Pour une integration eventuelle dans Cockpit OS
1. Commencer par **la lecture seule** (fiable) : rapport tuning en polling >= 500 ms, file videe avant chaque lecture.
2. Toute ecriture doit garder : lecture stable, un champ a la fois, relecture, verrou, backup.
3. Avant de decider d'ecrire pour de bon : tester la persistance (SAVE) et les bornes, decision separee.
