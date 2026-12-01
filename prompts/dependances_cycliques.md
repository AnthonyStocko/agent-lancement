=== CONTRÔLE OBLIGATOIRE : AUCUNE DÉPENDANCE CYCLIQUE ===
Cette vérification est à faire à CHAQUE lancement, quelle que soit l'étape (cadrage, reprise ou révision d'une
analyse, découpe d'épopée, patch), même si une analyse ou une branche précédente existe déjà : ne te fie pas à un
contrôle fait lors d'une exécution antérieure, refais-le sur le code actuel.

1. Liste chaque dépendance que la solution ajoute ou suppose (A → B) entre modules Maven (`pom.xml`), composants KIS
   (`kis.descriptor.yaml` : `dependencies`, `compile-dependencies`, `test-dependencies`), dépôts ou tâches enfants.
2. Pour chacune, vérifie que B ne dépend pas déjà de A, ni directement ni par transitivité (B → C → A), par exemple :
   `mvn -q dependency:tree -pl <module-B>` filtré sur A, et lecture du `kis.descriptor.yaml` de B et des composants
   qu'il référence.
3. Respecte le sens des couches : `-datamodel` ← `-datarepository` ← `-rule` ← `-action` ← UI / `-app`, et un module
   standard ne dépend jamais d'un module spécifique client. Une couche basse ne dépend jamais d'une couche haute.
4. Si un cycle apparaît, ne le crée pas : déplace le code vers le module le plus bas commun ou extrais une interface.
   Si aucune solution sans cycle n'existe, arrête-toi et signale-le explicitement au lieu de produire le livrable.
5. Écris le résultat dans le livrable de l'étape (analyse/cadrage, manifeste d'épopée ou compte rendu du patch), sous
   le titre « Contrôle des dépendances cycliques » : chaque dépendance vérifiée (A → B), la commande ou le fichier
   utilisé comme preuve, et la conclusion « aucun cycle » ou le cycle détecté. Si la solution n'ajoute aucune
   dépendance, écris-le aussi.
