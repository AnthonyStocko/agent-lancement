"""
Contrôle sans IA des dépendances cycliques introduites par un patch ou annoncées par une analyse.

Un cycle est cherché à deux niveaux :
- artefact : B (ou une de ses dépendances transitives) dépend déjà de A ;
- domaine : B (ou une de ses dépendances transitives) appartient au domaine de A alors que B est d'un autre domaine.
  Exemple SPEC-2209 : `spec-wms-content-core` → `wms-preparation-datarepository`, qui dépend de
  `wms-content-datarepository` : boucle content → preparation → content.

Les dépendances de B sont lues dans les `pom.xml` du dépôt client (état de la branche courante), puis dans le dépôt
Maven local (`~/.m2/repository`, ou MAVEN_REPO_LOCAL). Les dépendances de scope `test` sont ignorées.
"""
import glob
import os
import re
import xml.etree.ElementTree as ET

# Familles de modules ODATiO : le domaine est la famille suivie du premier mot (wms-content, wms-preparation, ref-product…)
_DOMAIN_RE = re.compile(r"(?:^|[-/])(wms|ref|tms|exc|ui)-([a-z0-9]+)")
_MAX_NODES = 800


def domain(name: str) -> str:
    """Domaine fonctionnel d'un artefact ou composant KIS ('' si inconnu) : 'wms-content', 'wms-preparation'…"""
    match = _DOMAIN_RE.search((name or "").lower())
    return f"{match.group(1)}-{match.group(2)}" if match else ""


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _pom_info(path: str):
    """(artifactId, [artifactId des dépendances hors test]) d'un pom, ou (None, []) s'il est illisible."""
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return None, []
    artifact, deps = None, []
    for child in root:
        name = _local_name(child.tag)
        if name == "artifactId":
            artifact = (child.text or "").strip()
        elif name == "dependencies":
            for dep in child:
                fields = {_local_name(f.tag): (f.text or "").strip() for f in dep}
                if fields.get("artifactId") and fields.get("scope") != "test":
                    deps.append(fields["artifactId"])
    return artifact, deps


def maven_repo() -> str:
    return os.getenv("MAVEN_REPO_LOCAL", "").strip() or os.path.join(os.path.expanduser("~"), ".m2", "repository")


class DependencyGraph:
    """Dépendances directes par artefact : poms du dépôt client d'abord, dépôt Maven local ensuite."""

    def __init__(self, client_repo: str = "", m2: str = ""):
        self.m2 = m2 or maven_repo()
        self.local = {}
        if client_repo and os.path.isdir(client_repo):
            for path in glob.glob(os.path.join(client_repo, "**", "pom.xml"), recursive=True):
                if f"{os.sep}target{os.sep}" in path:
                    continue
                artifact, deps = _pom_info(path)
                if artifact:
                    self.local[artifact] = deps
        self._cache = {}
        self._m2_index = None

    def _m2_pom(self, artifact: str) -> str:
        """Pom le plus récent de l'artefact dans le dépôt Maven local (index construit en un seul parcours)."""
        if self._m2_index is None:
            self._m2_index = {}
            for folder, _, files in os.walk(self.m2):
                for name in files:
                    if name.endswith(".pom"):
                        path = os.path.join(folder, name)
                        artifact_id = os.path.basename(os.path.dirname(folder))
                        best = self._m2_index.get(artifact_id)
                        if not best or os.path.getmtime(path) > os.path.getmtime(best):
                            self._m2_index[artifact_id] = path
        return self._m2_index.get(artifact, "")

    def deps(self, artifact: str):
        if artifact in self.local:
            return self.local[artifact]
        if artifact not in self._cache:
            pom = self._m2_pom(artifact)
            self._cache[artifact] = _pom_info(pom)[1] if pom else []
        return self._cache[artifact]

    def known(self, artifact: str) -> bool:
        return artifact in self.local or bool(self._m2_pom(artifact))

    def normalize(self, name: str) -> str:
        """Nom de dossier ou d'artefact → artifactId connu (dossier 'client-spec-x' pour l'artefact 'spec-x')."""
        if name in self.local or self._m2_pom(name):
            return name
        return next((a for a in sorted(self.local, key=len, reverse=True) if name.endswith("-" + a)), name)

    def resolve(self, component: str) -> str:
        """Composant KIS (a-sis/wms-x-y-z) → artefact Maven connu le plus long qui le préfixe."""
        name = component.split("/")[-1].strip()
        parts = name.split("-")
        for end in range(len(parts), 1, -1):
            candidate = "-".join(parts[:end])
            if self.known(candidate):
                return candidate
        return name

    def path_to(self, start: str, target_artifact: str, target_domain: str):
        """Chemin start → … vers target_artifact, ou vers un artefact du domaine target_domain (BFS)."""
        queue, parents, seen = [start], {start: None}, {start}
        while queue and len(seen) < _MAX_NODES:
            node = queue.pop(0)
            for dep in self.deps(node):
                if dep in seen:
                    continue
                seen.add(dep)
                parents[dep] = node
                if dep == target_artifact or (target_domain and domain(dep) == target_domain):
                    chain = [dep]
                    while parents[chain[-1]] is not None:
                        chain.append(parents[chain[-1]])
                    return list(reversed(chain))
                queue.append(dep)
        return None


def check(source: str, target: str, graph: DependencyGraph):
    """Cycle créé par source → target : message, ou None."""
    source = graph.normalize(source)
    target = graph.resolve(target) if "/" in target else graph.normalize(target)
    if target == source:
        return None
    source_domain, target_domain = domain(source), domain(target)
    # Cycle de domaine : seulement entre deux domaines connus et différents
    cross_domain = source_domain if source_domain and target_domain and target_domain != source_domain else ""
    chain = graph.path_to(target, source, cross_domain)
    if not chain:
        return None
    level = "artefact" if chain[-1] == source else f"domaine {source_domain}"
    return f"{source} → " + " → ".join(chain) + f" (cycle de {level})"


# --- Dépendances ajoutées par un patch -------------------------------------------------------------------------------

_DIFF_FILE_RE = re.compile(r"^diff --git a/(\S+) b/(\S+)")


def added_dependencies(patch_text: str, client_repo: str = ""):
    """[(module source, dépendance ajoutée, fichier)] lues dans les lignes '+' des pom.xml et kis.descriptor.yaml."""
    found, current, in_dep, dep_lines, yaml_key = [], "", False, [], ""
    for line in (patch_text or "").splitlines():
        header = _DIFF_FILE_RE.match(line)
        if header:
            current, in_dep, yaml_key = header.group(2), False, ""
            continue
        if not current or not line.startswith(("+", " ")) or line.startswith("+++"):
            continue
        body = line[1:]
        module = _module_of(current, client_repo)
        if current.endswith("pom.xml"):
            if "<dependency>" in body:
                in_dep, dep_lines = True, []
            if in_dep:
                dep_lines.append((line.startswith("+"), body))
            if "</dependency>" in body and in_dep:
                in_dep = False
                artifact = next((re.search(r"<artifactId>\s*([^<\s]+)", b).group(1) for _, b in dep_lines
                                 if "<artifactId>" in b), "")
                is_test = any("<scope>test</scope>" in b for _, b in dep_lines)
                if artifact and not is_test and any(added for added, _ in dep_lines):
                    found.append((module, artifact, current))
        elif current.endswith("kis.descriptor.yaml"):
            key = re.match(r"\s*([\w-]+):\s*$", body)
            if key:
                yaml_key = key.group(1)
                continue
            match = re.match(r"\s*-\s*([\w.-]+/[\w.-]+)\s*$", body)
            if (line.startswith("+") and match and domain(match.group(1))
                    and yaml_key not in ("test-dependencies", "compile-dependencies")):
                found.append((module, match.group(1), current))
    return [(m, d, f) for m, d, f in found if m]


def _module_of(path: str, client_repo: str) -> str:
    """artifactId du module qui contient le fichier (pom du dossier), sinon nom du dossier."""
    folder = os.path.dirname(path)
    if client_repo:
        artifact, _ = _pom_info(os.path.join(client_repo, folder, "pom.xml"))
        if artifact:
            return artifact
    return os.path.basename(folder)


def check_patch(patch_text: str, client_repo: str = "", graph: DependencyGraph = None):
    """Cycles introduits par le patch : [(fichier, message)]."""
    graph = graph or DependencyGraph(client_repo)
    cycles = []
    for module, dep, path in added_dependencies(patch_text, client_repo):
        message = check(module, dep, graph)
        if message:
            cycles.append((path, message))
    return cycles


# --- Dépendances annoncées par une analyse -------------------------------------------------------------------------

_ARROW_RE = re.compile(r"`([\w./-]+)`\s*(?:→|->)\s*`([\w./-]+)`")


def announced_dependencies(analysis_text: str):
    """Paires `A` → `B` écrites par l'agent dans l'analyse (section « Contrôle des dépendances cycliques » en tête)."""
    return list(dict.fromkeys(_ARROW_RE.findall(analysis_text or "")))


def check_analysis(analysis_text: str, client_repo: str = "", graph: DependencyGraph = None):
    graph = graph or DependencyGraph(client_repo)
    cycles = []
    for source, target in announced_dependencies(analysis_text):
        message = check(source, target, graph)
        if message:
            cycles.append(message)
    return cycles
