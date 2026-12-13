from pathlib import Path

import pytest

from odisseu_rag.answer import perguntar
from odisseu_rag.evaluate import avaliar
from odisseu_rag.index import Indice

CORPUS = Path(__file__).parent.parent / "corpus"


@pytest.fixture()
def indice(tmp_path):
    idx = Indice(tmp_path / "teste.db")
    idx.indexar_pasta(CORPUS)
    yield idx
    idx.fechar()


def test_busca_hibrida_relevante_primeiro(indice):
    trechos = indice.buscar("o que significa conclusão no processo?")
    assert trechos
    assert "glossario" in trechos[0].documento
    assert "Conclusão" in trechos[0].texto
    assert trechos[0].score >= trechos[-1].score
    assert trechos[0].citacao().startswith("[")


def test_idempotencia_por_hash(indice):
    antes = indice.estatisticas()
    resultado = indice.indexar_pasta(CORPUS)
    depois = indice.estatisticas()
    assert resultado["indexados"] == 0
    assert resultado["ja_indexados"] == antes["documentos"]
    assert depois["trechos"] == antes["trechos"]


def test_documento_alterado_substitui(tmp_path):
    pasta = tmp_path / "docs"
    pasta.mkdir()
    arquivo = pasta / "nota.md"
    arquivo.write_text("# Nota\n\nConteúdo sobre intimação eletrônica.",
                       encoding="utf-8")
    idx = Indice(tmp_path / "t.db")
    idx.indexar_pasta(pasta)
    arquivo.write_text("# Nota\n\nConteúdo novo sobre audiência virtual.",
                       encoding="utf-8")
    resultado = idx.indexar_pasta(pasta)
    assert resultado["indexados"] == 1
    assert idx.estatisticas()["documentos"] == 1
    assert idx.buscar("audiência virtual")
    idx.fechar()


def test_perguntar_com_citacoes_e_sem_inventar(indice):
    resultado = perguntar(indice, "prazo de arrependimento compra internet")
    assert resultado["modo"] == "extrativo"
    assert resultado["resposta"] is None
    assert resultado["trechos"]
    assert "SOMENTE os trechos" in resultado["prompt"]
    assert resultado["trechos"][0]["citacao"] in resultado["prompt"]


def test_sem_base_sem_resposta(indice):
    resultado = perguntar(indice, "receita de bolo de cenoura com chocolate")
    # Pode recuperar algo fraco; se recuperar, cita. Sem trecho, não inventa.
    if not resultado["trechos"]:
        assert resultado["modo"] == "sem_base"
        assert resultado["resposta"] is None


def test_avaliacao_corpus_exemplo(indice):
    import json
    perguntas = json.loads(
        (CORPUS.parent / "eval" / "perguntas-douradas.json")
        .read_text(encoding="utf-8"))
    resultado = avaliar(indice, perguntas, k=3)
    assert resultado["perguntas"] == 12
    assert resultado["recall_at_k"] >= 0.9
    assert resultado["mrr"] >= 0.8
