# Résultats de l'évaluation

Cinq questions variées posées au RAG le 16/12/2026, avec les petits modèles par défaut (Qwen3-Embedding 0.6B,
Qwen3-Reranker 0.6B, Qwen3.5 2B) sur processeur (Mac 8 Go, Docker limité à 4 Go, override
`docker-compose.override.yml`). Livre : *Le Tour du monde en quatre-vingts jours*, 323 chunks indexés.

Reproduire : `python evaluer.py` (livre indexé, pile lancée). Le script mesure chaque étape et écrit les données
brutes (réponse complète, 20 chunks trouvés, 5 sources retenues, durées) dans
[`resultats.json`](resultats.json). Les réponses attendues ont été vérifiées dans `livre.txt` avant l'essai ;
les verdicts ci-dessous sont rédigés à la main.

## Synthèse

| # | Type | Question | Verdict | Durée |
|---|---|---|---|---|
| 1 | nombre | Quelle somme Phileas Fogg parie-t-il au Reform-Club ? | ✅ juste | 4 min 41 s |
| 2 | nom propre | Comment s'appelle le domestique de Phileas Fogg ? | ✅ juste | 4 min 21 s |
| 3 | lieu | Dans quelle rue de Londres habite Phileas Fogg ? | ❌ faux | 4 min 26 s |
| 4 | sens | Pourquoi Phileas Fogg gagne-t-il finalement son pari alors qu'il se croit en retard ? | ✅ juste (explication confuse) | 5 min 30 s |
| 5 | hors du livre | Quel est le nom du chien de Phileas Fogg ? | ✅ juste | 3 min 32 s |

**Bilan : 4 réponses justes sur 5.** Durée moyenne : **4 min 30 s** par question, dont environ 2 min de reranking
et 2 à 3 min de LLM ; la recherche hybride prend 1 à 3 s.

| Étape (moyenne sur 5) | Durée |
|---|---|
| Recherche hybride (embedding de la question + Qdrant) | 1,3 s |
| Voisins | 0,2 s |
| Reranking (20 passages) | 120 s |
| LLM (5 passages) | 148 s |

## Détail par question

Les sources sont les 5 passages donnés au LLM, dans l'ordre du reranker ; « chunk » est le numéro du chunk trouvé
par la recherche (le passage contient aussi ses voisins n-1 et n+1).

### 1. Nombre : la somme du pari

- **Attendu** : vingt mille livres (« Je parie vingt mille livres contre qui voudra… »).
- **Réponse** : « Phileas Fogg parie **vingt mille livres** (500 000 F) contre les six collègues du Reform-Club
  (Stuart, Fallentin, Sullivan, Flanagan et Ralph). », puis des citations de [2] à [6].
- **Sources** : [1] chunk 25, [2] chunk 26 (le pari), [3] chunk 309, [4] chunk 304, [5] chunk 311.
- **Durées** : recherche 2,6 s, reranking 103,4 s, LLM 174,1 s, total 280,7 s.
- **Verdict** : ✅ juste ; la somme vient bien du passage [2]. Défauts de fidélité : il annonce « six collègues »
  et en nomme cinq (ils sont cinq), et il cite un passage **[6] qui n'existe pas**.

### 2. Nom propre : le domestique

- **Attendu** : Passepartout (« Jean, n'en déplaise à monsieur… Jean Passepartout »).
- **Réponse** : « le nom du domestique est **Jean Passepartout** », citation exacte du passage [1].
- **Sources** : [1] chunk 9 (l'arrivée de Passepartout), [2] chunk 10, [3] chunk 111, [4] chunk 45, [5] chunk 110.
- **Durées** : recherche 1,1 s, reranking 128,0 s, LLM 132,1 s, total 261,2 s.
- **Verdict** : ✅ juste et correctement sourcé.

### 3. Lieu : la rue de Phileas Fogg

- **Attendu** : Saville-row, au numéro 7 (« la maison portant le numéro 7 de Saville-row »).
- **Réponse** : « Le passage [3] mentionne que Passepartout demeura seul dans la maison de Saville-row. Cependant,
  le texte ne précise pas la rue exacte […] Pas dans le livre. »
- **Sources** : [1] chunk 10, [2] chunk 206, [3] chunk 11, [4] chunk 294, [5] chunk 208.
- **Durées** : recherche 0,8 s, reranking 118,3 s, LLM 146,4 s, total 265,6 s.
- **Verdict** : ❌ faux. Deux causes :
  1. **Recherche** : le chunk 4, qui contient la phrase attendue, n'est pas dans les 20 résultats. Le mot « rue »
     n'apparaît pas dans le texte (Verne écrit « Saville-row »), donc BM25 ne l'aide pas, et la recherche dense ne
     le classe pas assez haut.
  2. **LLM** : l'information était pourtant présente en [3] (« la maison de Saville-row »), mais le modèle de 2B
     n'a pas osé faire le lien et s'est réfugié dans « Pas dans le livre ». La consigne anti-invention, utile en
     question 5, le rend ici trop prudent.

### 4. Sens : pourquoi il gagne son pari

- **Attendu** : en voyageant vers l'est, il a gagné un jour sans s'en apercevoir ; il arrive le vendredi
  20 décembre en se croyant au samedi 21.
- **Réponse** : il a gagné « **un jour** » ; il « croyait être au samedi soir, 21 décembre, alors qu'il n'était
  qu'au vendredi, 20 décembre » parce qu'il allait « vers l'**est** » ; il voyait le soleil passer 80 fois au
  méridien contre 79 pour ses collègues. Il ajoute le bilan financier (environ 19 000 livres dépensées, le reste
  partagé entre Passepartout et Fix).
- **Sources** : [1] chunk 309, [2] chunk 311 (l'explication), [3] chunk 305, [4] chunk 312, [5] chunk 295.
- **Durées** : recherche 0,9 s, reranking 122,5 s, LLM 206,1 s, total 329,6 s.
- **Verdict** : ✅ juste sur le fond (les bons passages sont trouvés et l'explication principale y est), mais
  l'explication est **confuse** : il écrit qu'il « avait perdu ce jour » puis qu'il l'a gagné, et parle de
  « quatre minutes par jour » au lieu de quatre minutes par degré de longitude.

### 5. Hors du livre : le chien

- **Attendu** : « Pas dans le livre » (Phileas Fogg n'a pas de chien).
- **Réponse** : « Pas dans le livre. »
- **Sources** : [1] chunk 78, [2] chunk 79 (l'éléphant), [3] chunk 276, [4] chunk 140, [5] chunk 63.
- **Durées** : recherche 1,3 s, reranking 128,9 s, LLM 81,9 s, total 212,3 s.
- **Verdict** : ✅ juste : aucune invention, la réponse la plus courte (d'où le LLM le plus rapide).

## Analyse des limites

- **Vocabulaire de la question différent de celui du livre** (question 3) : la partie BM25 de la recherche
  hybride ne retrouve que les mots exacts, et l'embedding 0.6B n'a pas suffi à rapprocher « rue » de
  « Saville-row ». Pistes : reformuler la question (ou en générer plusieurs variantes avec le LLM), augmenter
  `N_RECHERCHE` au prix d'un reranking plus long, ou passer au grand modèle d'embedding.
- **Petit LLM (2B)** : il trouve la bonne réponse quand elle est explicite, mais il invente des numéros de
  passage ([6]), mélange les détails et se contredit (questions 1 et 4). Il est aussi trop prudent quand il faut
  relier deux informations (question 3). Le grand modèle (9B) devrait corriger une partie de ces défauts, mais il
  ne tient pas dans 4 Go.
- **Citations non vérifiées** : rien ne contrôle que les numéros cités existent ni que les citations sont
  littérales. Un contrôle simple après coup (numéros entre 1 et 5, citation présente dans le passage) éviterait le
  [6] de la question 1.
- **Lenteur** : 3 min 30 s à 5 min 30 s par question sur processeur, presque tout en reranking (20 passages
  d'environ 4 500 caractères) et en génération. La recherche elle-même est quasi instantanée.
- **Échantillon** : 5 questions, une seule exécution chacune. Le LLM a une `temperature` de 0,2 : une autre
  exécution peut formuler différemment. Le résultat donne un ordre de grandeur, pas une mesure statistique.
- **Bruit indexé** : l'en-tête et la licence Project Gutenberg (en anglais) font partie des 323 chunks ; ils ne
  sont pas remontés dans les 5 sources de cette évaluation, mais le chunk 0 apparaît dans les 20 résultats de la
  question du sujet.
