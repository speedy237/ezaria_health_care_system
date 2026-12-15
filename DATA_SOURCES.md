# Catalogue initial — contrôler licence et conditions avant ingestion
| Source | URL officielle | Usage | Accès / règle |
|---|---|---|---|
| PubMed | https://www.ncbi.nlm.nih.gov/books/NBK25501/ | métadonnées/résumés | API E-utilities; droits du texte à vérifier |
| Europe PMC | https://europepmc.org/RestfulWebService | recherche et OA | filtrer licences |
| PMC OA | https://pmc.ncbi.nlm.nih.gov/tools/developers/ | texte intégral | uniquement sous-ensemble autorisé |
| ClinicalTrials.gov | https://clinicaltrials.gov/data-api/api | études, NCT, critères | API v2 publique |
| HAS | https://www.has-sante.fr/ | recommandations FR | revue manuelle des droits, pas de scraping massif |
| INCa | https://www.cancer.fr/ | oncologie | revue manuelle |
| Orphadata | https://www.orphadata.com/ | maladies rares | licence par produit |
| ClinVar | https://www.ncbi.nlm.nih.gov/clinvar/ | variants | conditions par source |
| CIViC | https://civicdb.org/ | variants oncologiques | vérifier version/licence |
| Open Targets | https://platform.opentargets.org/ | cibles | vérifier licences amont |
| Synthea | https://github.com/synthetichealth/synthea | dossiers FHIR synthétiques | générer avec seed; couverture à tester |
| TCIA | https://www.cancerimagingarchive.net/ | imagerie | licence par collection, sélection manuelle |
| GDC/TCGA | https://portal.gdc.cancer.gov/ | génomique | seulement fichiers ouverts autorisés |
| PhysioNet MIMIC | https://physionet.org/content/mimiciv/ | clinique | accréditation/DUA; bloqué par défaut |
| MIMIC-CXR | https://physionet.org/content/mimic-cxr/ | image et notes | accréditation/DUA; bloqué par défaut |
| ADNI | https://adni.loni.usc.edu/ | neurologie | demande; bloqué par défaut |
| BraTS | https://www.med.upenn.edu/cbica/brats/ | IRM | conditions par édition |
| PTB-XL | https://physionet.org/content/ptb-xl/ | ECG | vérifier licence/version |
## Quotas initiaux
Smoke: 50 références, 20 essais, 10 dossiers synthétiques, 1 fixture DICOM synthétique. P0: 5 000 références autorisées, 1 000 essais, 100 patients, 20–100 examens d'une indication autorisée si disponibles. Objectif étendu: 71 000 enregistrements avant déduplication, 1 000 patients puis 10 000 si utile; pas de téléchargement massif sans validation espace/budget. Les volumes sont des objectifs, pas des données acquises.
