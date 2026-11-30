"""Doc ODATiO dans les modèles de Lancement (cas déplacés de test_odatio_docs d'agent-scrum-master)."""
import importlib
import io
import os
import re
import sys

import pytest

RULES = {
    "cadrage": "N'écris rien dans Jira", "refine": "Ne génère AUCUN patch", "epic_cadrage": "Tu ne poses aucune question",
    "patch": "Tu ne dois JAMAIS poser de questions",
}

BASE = "https://docs.exemple.test/doc/produit/development/index.html"


@pytest.fixture(scope="module")
def main_module():
    saved = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
    try:
        return importlib.import_module("main")
    finally:
        sys.stdout, sys.stderr = saved


@pytest.mark.parametrize("name", sorted(RULES))
def test_prompts_carry_the_doc_block_and_keep_their_rules(main_module, name):
    with open(os.path.join(main_module.DEFAULT_PROMPTS_DIR, f"{name}.md"), encoding="utf-8") as f:
        names = set(re.findall(r"\$\{(\w+)\}", f.read()))
    assert "odatio_docs_block" in names
    text = main_module.render_prompt(name, **{k: k for k in names - {"odatio_docs_block"}},
                                     odatio_docs_block="BLOC_DOC_ODATIO")
    assert "BLOC_DOC_ODATIO" in text and RULES[name] in text
    # Appel sans la doc : bloc vide, aucune variable inconnue
    assert "odatio_docs_block" not in main_module.render_prompt(name, **{k: k for k in names - {"odatio_docs_block"}})


def test_cadrage_prompt_cites_the_consulted_documentation(main_module):
    with open(os.path.join(main_module.DEFAULT_PROMPTS_DIR, "cadrage.md"), encoding="utf-8") as f:
        assert "**Documentation consultée**" in f.read()


FORK_RULE = "**Modifier un comportement du standard**"


@pytest.fixture(scope="module")
def conventions(main_module):
    path = os.path.join(main_module.DEFAULT_PROMPTS_DIR, "odatio-specific-code-conventions-dev.md")
    with open(path, encoding="utf-8") as f:
        return f.read()


def _section(text, start, end):
    return text[text.index(start):text.index(end)]


def test_conventions_section1_carries_fork_rule(conventions):
    section = _section(conventions, "## 1. ", "## 2. ")
    assert FORK_RULE in section
    assert "fork" in section and "SPECIFIC" in section
    # Les déclarations qui cassent au runtime et non au build restent citées
    assert "kis.descriptor.yaml" in section and "pom.xml" in section and "## FORK ##" in section


def test_conventions_naming_rule_mentions_fork_exception(conventions):
    section = _section(conventions, "## 2. ", "## 3. ")
    assert "sans exception" not in section
    assert "§1" in section and "fork" in section and "SPECIFIC" in section


def test_conventions_fork_rule_is_generic(conventions):
    rule = _section(conventions, FORK_RULE, "## 2. ")
    assert not re.search(r"\b[A-Z]{2,}-\d+\b", rule), "aucune clé de ticket"
    assert set(re.findall(r"\bSpec[A-Z]\w*", rule)) <= {"SpecXxx"}, "aucune classe réelle"
    assert set(re.findall(r"`([a-z0-9-]+)/", rule)) <= {"xxx", "a-sis"}, "aucun préfixe client"
    assert set(re.findall(r"\bwms-[\w-]+-backend\b", rule)) <= {"wms-yyy-backend"}, "aucun dépôt réel"


CADRAGE_FORK_RULE = "**Fork du standard**"
IMPACTED = "**Composants & Fichiers Impactés**"


@pytest.fixture(scope="module")
def cadrage_rendered(main_module):
    with open(os.path.join(main_module.DEFAULT_PROMPTS_DIR, "cadrage.md"), encoding="utf-8") as f:
        names = set(re.findall(r"\$\{(\w+)\}", f.read()))
    return main_module.render_prompt("cadrage", **{k: f"<{k}>" for k in names})


def _line(text, start):
    begin = text.index(start)
    return text[begin:text.index("\n", begin)]


def test_cadrage_prompt_checks_the_fork_before_a_spec_copy(cadrage_rendered):
    rule = _line(cadrage_rendered, CADRAGE_FORK_RULE)
    assert "fork" in rule and "kis.descriptor.yaml" in rule and "bundle.list" in rule and "## FORK ##" in rule
    assert "pas de point d'extension" in rule and "copie Spec" in rule
    assert "§1 des conventions" in rule
    assert "absent ou illisible" in rule, "fork inaccessible : signalé, jamais supposé"


def test_cadrage_fork_rule_sits_in_the_analysis(cadrage_rendered):
    # Consigne d'exploration du code (étape 6), avant la rédaction (étape 7)
    assert cadrage_rendered.index("6. <repo_scope>") < cadrage_rendered.index(CADRAGE_FORK_RULE) \
        < cadrage_rendered.index("\n7. ")
    impacted = _line(cadrage_rendered, IMPACTED)
    assert cadrage_rendered.index("Partie 2") < cadrage_rendered.index(IMPACTED)
    assert "fork modifié" in impacted and "## FORK ##" in impacted and "kis.descriptor.yaml" in impacted
    assert "raison d'une copie Spec" in impacted


def test_cadrage_fork_rule_is_generic(cadrage_rendered):
    added = _line(cadrage_rendered, CADRAGE_FORK_RULE) + "\n" + _line(cadrage_rendered, IMPACTED)
    assert not re.search(r"\b[A-Z]{2,}-\d+\b", added), "aucune clé de ticket"
    assert set(re.findall(r"\bSpec[A-Z]\w*", added)) <= {"SpecXxx"}, "aucune classe réelle"
    assert set(re.findall(r"`([a-z0-9-]+)/", added)) <= {"xxx", "a-sis"}, "aucun préfixe client"
    assert set(re.findall(r"\bwms-[\w-]+-backend\b", added)) <= {"wms-yyy-backend"}, "aucun dépôt réel"
