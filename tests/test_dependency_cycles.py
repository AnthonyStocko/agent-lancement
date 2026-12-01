"""Contrôle sans IA des dépendances cycliques (tools/dependency_cycles.py) : cas SPEC-2209 reproduit."""
from tools import dependency_cycles as dc


def _pom(path, artifact, deps):
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(
        f"<dependency><groupId>a-sis</groupId><artifactId>{a}</artifactId>"
        + (f"<scope>{s}</scope>" if s else "") + "</dependency>"
        for a, s in deps)
    path.write_text(f'<project xmlns="http://maven.apache.org/POM/4.0.0"><artifactId>{artifact}</artifactId>'
                    f"<dependencies>{body}</dependencies></project>", encoding="utf-8")


def _m2(root, artifact, deps):
    _pom(root / "a-sis" / artifact / "26.22" / f"{artifact}-26.22.pom", artifact, deps)


def _graph(tmp_path):
    m2, repo = tmp_path / "m2", tmp_path / "client"
    _m2(m2, "wms-preparation-datarepository", [("wms-content-datarepository", ""), ("util-test-common", "test")])
    _m2(m2, "wms-content-datarepository", [("wms-content-datamodel", "")])
    _m2(m2, "wms-content-datamodel", [("ref-product-datamodel", "")])
    _m2(m2, "ref-product-datamodel", [])
    _m2(m2, "wms-tooling", [("wms-content-datamodel", "test")])
    _pom(repo / "client-wms-content" / "client-spec-wms-content-core" / "pom.xml", "spec-wms-content-core",
         [("wms-content-datarepository", "")])
    _pom(repo / "client-wms-goodsin" / "client-spec-wms-goodsin-core" / "pom.xml", "spec-wms-goodsin-core",
         [("wms-content-datamodel", "")])
    return dc.DependencyGraph(str(repo), str(m2)), str(repo)


PATCH = """diff --git a/client-wms-content/client-spec-wms-content-core/pom.xml b/client-wms-content/client-spec-wms-content-core/pom.xml
--- a/client-wms-content/client-spec-wms-content-core/pom.xml
+++ b/client-wms-content/client-spec-wms-content-core/pom.xml
@@ -10,6 +10,10 @@
     <dependencies>
+        <dependency>
+            <groupId>a-sis</groupId>
+            <artifactId>wms-preparation-datarepository</artifactId>
+        </dependency>
         <dependency>
             <artifactId>wms-content-datarepository</artifactId>
         </dependency>
"""


def test_domain_of_modules_and_components():
    assert dc.domain("apparel-spec-wms-content-core") == "wms-content"
    assert dc.domain("a-sis/wms-preparation-datarepository") == "wms-preparation"
    assert dc.domain("util-test-datamodel-wms") == "" and dc.domain("kis-io-json") == ""


def test_patch_creating_content_preparation_cycle_is_detected(tmp_path):
    graph, repo = _graph(tmp_path)
    assert dc.added_dependencies(PATCH, repo) == [
        ("spec-wms-content-core", "wms-preparation-datarepository",
         "client-wms-content/client-spec-wms-content-core/pom.xml")]
    cycles = dc.check_patch(PATCH, repo, graph)
    assert len(cycles) == 1 and "cycle de domaine wms-content" in cycles[0][1]
    assert "wms-preparation-datarepository → wms-content-datarepository" in cycles[0][1]


def test_legitimate_dependencies_are_accepted(tmp_path):
    graph, repo = _graph(tmp_path)
    assert dc.check("spec-wms-goodsin-core", "wms-content-datamodel", graph) is None
    assert dc.check("spec-wms-content-core", "ref-product-datamodel", graph) is None
    # Une dépendance de test ne compte pas
    assert dc.check("spec-wms-content-core", "wms-tooling", graph) is None


def test_artifact_level_cycle_is_detected(tmp_path):
    graph, _ = _graph(tmp_path)
    assert "cycle de artefact" in dc.check("wms-content-datamodel", "wms-content-datarepository", graph)


def test_test_scope_and_kis_test_dependencies_are_ignored(tmp_path):
    graph, repo = _graph(tmp_path)
    test_scope = PATCH.replace("</artifactId>\n+        </dependency>",
                               "</artifactId>\n+            <scope>test</scope>\n+        </dependency>", 1)
    assert dc.check_patch(test_scope, repo, graph) == []
    descriptor = """diff --git a/client-wms-content/client-spec-wms-content-core/kis.descriptor.yaml b/client-wms-content/client-spec-wms-content-core/kis.descriptor.yaml
+++ b/client-wms-content/client-spec-wms-content-core/kis.descriptor.yaml
@@ -1,4 +1,6 @@
     test-dependencies:
+      - a-sis/wms-preparation-datarepository
     dependencies:
+      - a-sis/wms-preparation-datarepository-core
"""
    found = dc.added_dependencies(descriptor, repo)
    assert [d for _, d, _ in found] == ["a-sis/wms-preparation-datarepository-core"]
    assert dc.check_patch(descriptor, repo, graph)  # composant KIS résolu vers l'artefact Maven


def test_analysis_announcing_a_cycle_is_flagged(tmp_path):
    graph, repo = _graph(tmp_path)
    text = ("## Contrôle des dépendances cycliques\n"
            "- Dépendance ajoutée : `apparel-spec-wms-content-core` → `wms-preparation-datarepository`.\n"
            "- Autre : `spec-wms-goodsin-core` -> `wms-content-datamodel`\n")
    cycles = dc.check_analysis(text, repo, graph)
    assert len(cycles) == 1 and "wms-preparation-datarepository" in cycles[0]


def _main():
    import importlib
    import io
    import sys
    saved = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
    try:
        return importlib.import_module("main")
    finally:
        sys.stdout, sys.stderr = saved


def test_patch_step_is_blocked_and_analysis_is_flagged(tmp_path, monkeypatch, capsys):
    main = _main()
    graph, repo = _graph(tmp_path)
    monkeypatch.setenv("MAVEN_REPO_LOCAL", graph.m2)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "PRJ-1-client.patch").write_text(PATCH, encoding="utf-8")
    assert main.check_dependency_cycles("patch", "PRJ-1", "", repo, 0) is False
    assert "Patch non attaché à Jira" in capsys.readouterr().out

    analysis = tmp_path / "PRJ-1-cadrage.md"
    analysis.write_text("Dépendance : `spec-wms-content-core` → `wms-preparation-datarepository`\n", encoding="utf-8")
    assert main.check_dependency_cycles("refine", "PRJ-1", str(analysis), repo, 0) is True
    assert "Contrôle automatique : dépendance cyclique détectée" in analysis.read_text(encoding="utf-8")


def test_patch_without_cycle_continues(tmp_path, monkeypatch, capsys):
    main = _main()
    graph, repo = _graph(tmp_path)
    monkeypatch.setenv("MAVEN_REPO_LOCAL", graph.m2)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "PRJ-2-client.patch").write_text(
        PATCH.replace("wms-preparation-datarepository", "ref-product-datamodel"), encoding="utf-8")
    assert main.check_dependency_cycles("patch", "PRJ-2", "", repo, 0) is True
    assert "Aucun cycle" in capsys.readouterr().out
