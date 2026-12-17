"""Shared fixtures. Nothing here calls a model or the network."""

from pathlib import Path

import pytest

from api.policy_loader import load_corpus

POLICY_DIR = Path(__file__).resolve().parent.parent / "policy"


class FakePolicyStore:
    """Stands in for PolicyStore.resolve() without opening an EverOS client."""

    def __init__(self, corpus):
        self._corpus = corpus

    def resolve(self, clause_id):
        return self._corpus.get(clause_id)


@pytest.fixture(scope="session")
def corpus():
    return load_corpus(POLICY_DIR)


@pytest.fixture
def policy_store(corpus):
    return FakePolicyStore(corpus)
