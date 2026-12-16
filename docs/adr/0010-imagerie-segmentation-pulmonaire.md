# ADR 0010 — Imagerie : Orthanc/OHIF et segmentation pulmonaire expérimentale

- Statut : accepté (2026-12-16), lot 05. Pilote de recherche, pas un dispositif médical.
- Accord de Louis : téléchargement du jeu NLM Montgomery (619 Mo) et des poids PSPNet (273 Mo), 2026-12-16.

## Contexte
Le lot 05 exige une seule tâche d'imagerie sur un jeu autorisé, un visualiseur privé, une
inférence réelle, une évaluation par patient sans fuite entraînement/test et une fusion
structurée. Contraintes : poste Windows, WSL 12 Go, GPU 6 Go déjà utilisé par le LLM, 0 €.

## Décisions
1. **Serveur d'images** : `orthancteam/orthanc:26.12.0` (Orthanc 1.13.1) avec plugins DICOMweb
   et OHIF. Licences : serveur GPL-3.0+, plugin DICOMweb **AGPL-3.0** (l'ensemble est alors
   considéré AGPL selon la FAQ Orthanc), plugin OHIF GPL, visualiseur OHIF MIT. Utilisés tels
   quels, sans modification, comme services séparés : acceptable pour le pilote ; toute
   distribution ou offre en service à des tiers exige une revue juridique (lot 10). Source :
   https://orthanc.uclouvain.be/book/faq/licensing.html. Profil compose
   `imaging`. Authentification obligatoire (mot de passe généré dans `.env`), port DICOM
   désactivé, publication sur 127.0.0.1 uniquement, 768 Mo max.
2. **Tâche** : segmentation des deux poumons sur radiographie thoracique de face.
3. **Données** : NLM Montgomery County CXR (138 patients, 1 image chacun, contours manuels
   supervisés par un radiologue). Pas de licence explicite : usage recherche et citation,
   pas de redistribution, pas d'envoi externe (registre des sources : `nlm_montgomery_cxr`).
4. **Modèle** : TorchXRayVision 1.5.7 `chestx_det.PSPNet` (Apache-2.0), entraîné sur
   ChestX-Det (Apache-2.0, issu de NIH ChestX-ray14) : aucune image Montgomery, donc aucune
   fuite. Inférence CPU (torch 2.15.0+cpu) pour laisser le GPU au LLM. Poids verrouillés par
   sha256 dans `services/api/models/models.lock.json`.
5. **Prétraitement** : remplissage en carré (pas de recadrage, qui couperait les culs-de-sac),
   512 px, seuil 0,5 ; prédiction ramenée à la résolution d'origine avant mesure.
6. **Évaluation** : Dice et IoU par patient contre les contours NLM, IC95 % par bootstrap,
   comparaison à une méthode de base sans apprentissage (Otsu + morphologie).
7. **Abstention** : poumon absent ou minuscule, poumon fragmenté, latéralité inversée,
   incertitude > 15 % de pixels entre 0,3 et 0,7. Aucun contour publié en cas d'abstention.
8. **Traçabilité** : DICOM SEG (highdicom 0.29.1) avec identification de l'algorithme, version
   et empreinte des poids, libellé « EXPERIMENTAL, non validée ». UID déterministes
   (republication idempotente, `OverwriteInstances`).
9. **Géométrie** : la radiographie n'a pas de repère patient 3D. Un repère plan nominal
   (orientation identité, épaisseur 1) est ajouté à la copie d'affichage pour que OHIF puisse
   superposer le SEG. Il ne sert à aucune mesure.
10. **Identité** : patients réels désidentifiés, pseudonymes `MC-####` dans un espace
    d'identifiants propre (`IssuerOfPatientID`). La fusion refuse toute jointure avec un autre
    espace (notamment les patients synthétiques Synthea). Date d'examen absente de la source :
    laissée vide, jamais inventée.

## Conséquences
- Une seule tâche, évaluée sur un seul jeu : les chiffres ne se transposent pas à d'autres
  populations ni à d'autres conventions de contour.
- La convention Montgomery exclut le poumon masqué par le cœur, ce qui pénalise le poumon
  gauche du modèle : l'écart mesuré est en partie conventionnel.
- Autres modalités (IRM, scanner, TEP, échographie) : non implémentées, restent derrière un
  futur indicateur (P1).
