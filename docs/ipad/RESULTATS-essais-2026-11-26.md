# Résultats de la séance d'essais (2026-11-26) et plan de correction

Source : retour de l'utilisateur sur [ESSAIS-A-FAIRE.md](ESSAIS-A-FAIRE.md). **Aucun code modifié à ce stade.**

## Validé sur le matériel
Préparation, rôles et liaison, onglet Média de l'iPad (hors tri, aléatoire), onglet Diagnostic + forçage (les tablettes suivent), pause du jeu, carburant / VE sans chevauchement, passage en course, pneus, électronique, cadran, états des boutons, demande d'arrêt, button box (effet, démarreur, garde-fou, réactivité, appui long), Endurance (affichage, « Touches », bandeau de session, drapeau jaune, temps restant), file d'attente musicale (cases 1 à 7). Plein écran assuré par les apps kiosk des deux tablettes.

## Non testé
Base Fanatec (§ 2 bis) : plus tard. Enregistrements SimHub (§ 6) : plus tard. Écart « leader général ou de catégorie » (question 1) : plus tard.

## Relevé du diagnostic
| Situation | Résultat |
|---|---|
| Menu (aucune session) | les 5 critères en ✘ ; « jeu lancé » et « jeu en pause » en ✔ |
| Garage | seul « pneus » en ✘ → l'écran reste en ATTENTE au garage |
| En piste, et en pause | tout en ✔ ; le réglage « pause = attente » fonctionne |

## À corriger
| N° | Demande ou défaut | Ce que la lecture du code montre |
|---|---|---|
| E1 | Comportement quand Deezer est fermé pendant que la file est active (§ 5 bis, case 8) | **Défaut reproduit** en simulation (essai à blanc) : Deezer fermé = titre vide et état « stopped », lu comme « fin de piste » → le serveur lance les pistes suivantes l'une après l'autre jusqu'au bout de la file (5 lancements pour 5 pistes). |
| E2 | Bouton aléatoire sans effet sur les 2 tablettes | Le bouton ne bascule que le réglage de Deezer (par le port de pilotage CDP). Cause probable, non prouvée : la file du serveur impose son propre ordre, donc ce réglage n'a pas d'effet ; à confirmer avant de corriger. Correction envisagée : aléatoire géré par la file du serveur quand elle est active. |
| E3 | iPad : trier les pistes comme sur la Samsung | La Samsung a un sélecteur de tri (`dz-sort-select`) ; l'iPad n'en a pas (décision D49 à revoir). |
| E4 | L'écran d'attente clignote parfois : passer à 500 ms | `ENTER_STANDBY_S` et `ENTER_LIVE_S` (core/race_state.py). Les deux à 500 ms, pour garder des temps égaux (choix précédent de l'utilisateur). |
| E5 | Supprimer le mode nuit automatique | `paintNight` (combine-tab-course.js). Le bouton reste, en manuel seulement ; choix mémorisé sur l'iPad. |
| E6 | Modes d'essuie-glace : auto, lent, rapide | Libellés actuels « mode 1 / 2 / 3 ». Hypothèse : 0 arrêt, 1 auto, 2 lent, 3 rapide (ordre à vérifier en jeu). |
| E7 | Samsung : à l'ouverture du clavier, l'app se réduit à l'espace restant | Cause probable : la fenêtre est redimensionnée par le clavier et l'app suit. À corriger en gardant la hauteur sans clavier, le champ saisi restant visible. À vérifier sur la tablette. |
| E8 | Choisir la touche de chaque bouton de la button box, depuis la Samsung (« oui, maintenant ») | Aujourd'hui : `buttonbox_config.json` à la main. À faire : écran dans les Réglages, réservé à l'écran maître, touches limitées à la liste acceptée par `scancode_input.py`. |

## Reporté par l'utilisateur
- **Classement** (ne fonctionne pas du tout) et **carte du circuit** (ne fonctionne pas) : à déboguer plus tard avec des relevés SimHub en course.
- **Plans des circuits** : l'utilisateur cherchera des cartes toutes faites, une par circuit et par variante (short, GP, international…), plutôt que l'enregistrement automatique de R3b. Ne pas faire évoluer l'enregistreur avant de les avoir reçues.
- Implémentation « concrète » de la carte (question 8) : plus tard.

## Erreurs de la liste d'essais
Les cases du § 5 sur les onglets de la Samsung et le glissement de page, ainsi que les questions 4 et 5, décrivaient l'ancien Endurance : la liste n'avait pas été nettoyée.

## Plan proposé (une phase à la fois, sauvegarde avant chacune)
| Phase | Contenu |
|---|---|
| C1 ✅ (à réessayer) | Musique : E1 (Deezer fermé), E2 (aléatoire), E3 (tri sur l'iPad) |
| C2 ✅ (à réessayer) | Réglages simples : E4 (500 ms), E5 (mode nuit manuel), E6 (essuie-glaces) |
| C3 ✅ (à réessayer) | E7 : clavier de la Samsung |
| C4 ✅ (à réessayer) | E8 : choix des touches de la button box |
| Plus tard | Classement, carte, base Fanatec, relevés SimHub |

## Question ouverte
Au garage, les pneus sont à 0 → les tablettes restent en ATTENTE jusqu'à la sortie en piste. Conforme à la définition choisie (température de pneu > 0). À garder, ou faut-il passer en direct dès le garage ? Par défaut : **on garde**.

## À réessayer après C1 à C4
Les cases ont été déplacées dans [ESSAIS-A-FAIRE.md](ESSAIS-A-FAIRE.md) le 2026-12-01.
