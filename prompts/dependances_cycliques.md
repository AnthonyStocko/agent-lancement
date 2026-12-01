=== CONTRÔLE OBLIGATOIRE : AUCUNE DÉPENDANCE CYCLIQUE ===
Cette vérification est à faire à CHAQUE lancement, quelle que soit l'étape (cadrage, reprise ou révision d'une
analyse, découpe d'épopée, patch), même si une analyse ou une branche précédente existe déjà : ne te fie pas à un
contrôle fait lors d'une exécution antérieure, refais-le sur le code actuel.

Un cycle se vérifie à DEUX niveaux, et le second est celui qu'on rate :
- artefact : B dépend déjà de A, directement ou transitivement ;
- DOMAINE : B, ou une dépendance transitive de B, appartient au domaine de A (wms-content, wms-preparation,
  wms-goodsin, ref-product…). Peu importe que B ne cite aucun module client : si B dépend du domaine de A, ajouter
  A → B crée la boucle domaine A → domaine B → domaine A.

Contre-exemple réel (SPEC-2209), à ne PAS reproduire : `spec-wms-content-core` → `wms-preparation-datarepository`.
`wms-preparation-datarepository` dépend de `wms-content-datamodel`, `wms-content-datarepository` et
`wms-content-datautil` : boucle content → preparation → content. Vérifier seulement que le module standard ne cite
aucun artefact client ne suffit PAS. Ordre connu : le domaine preparation dépend de content, donc un module du
domaine content ne dépend jamais d'un module preparation.

1. Liste chaque dépendance que la solution ajoute ou suppose (A → B) entre modules Maven (`pom.xml`), composants KIS
   (`kis.descriptor.yaml` : `dependencies`), dépôts ou tâches enfants.
2. Pour chacune, liste TOUTES les dépendances de B, transitives comprises : `mvn -q dependency:tree -pl <module-B>`
   si le module est dans le dépôt, sinon le pom de B dans `~/.m2/repository/<groupe>/<B>/<version>/` puis ceux de ses
   dépendances. Vérifie qu'aucune n'est A ni n'appartient au domaine de A.
3. Si un cycle apparaît, ne le crée pas : place le traitement dans le domaine qui dépend déjà de l'autre (ici côté
   preparation, ou en passant par une donnée du domaine content), ou extrais une interface dans le domaine bas.
   Si aucune solution sans cycle n'existe, arrête-toi et signale-le explicitement au lieu de produire le livrable.
4. Si une branche ou un patch existant contient une dépendance cyclique, CORRIGE le code : ne te contente pas de
   régénérer le patch. Si l'analyse validée prévoit cette dépendance, signale que l'analyse est à reprendre.
5. Écris le résultat dans le livrable de l'étape (analyse/cadrage, manifeste d'épopée ou compte rendu du patch), sous
   le titre « Contrôle des dépendances cycliques » : chaque dépendance vérifiée au format `A` → `B` (noms exacts entre
   accents graves), les dépendances transitives de B qui appartiennent à un domaine (preuve : commande ou pom lu), et
   la conclusion « aucun cycle » ou le cycle détecté. Si la solution n'ajoute aucune dépendance, écris-le aussi.

Un contrôle automatique relit ensuite ces dépendances : un patch qui introduit un cycle n'est pas attaché à Jira et
l'étape est en échec ; une analyse qui en annonce un est marquée à corriger.
