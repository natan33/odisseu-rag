import pytest

from odisseu_rag.text import chunking, normalizar, tokenizar


def test_tokenizar_remove_acentos_e_stopwords():
    assert normalizar("Intimação") == "intimacao"
    tokens = tokenizar("A intimação do réu para a audiência")
    assert "intimacao" in tokens
    assert "audiencia" in tokens
    assert "a" not in tokens and "para" not in tokens


def test_chunking_respeita_artigos():
    texto = ("Art. 1º Primeiro artigo sobre prazos em dias úteis.\n\n"
             "Art. 2º Segundo artigo sobre intimação e citação.")
    trechos = chunking(texto, tamanho=10, overlap=2)
    assert len(trechos) >= 2
    assert any("Primeiro artigo" in t.texto for t in trechos)
    assert [t.posicao for t in trechos] == list(range(len(trechos)))


def test_chunking_fatia_bloco_grande_com_overlap():
    texto = " ".join(f"palavra{i}" for i in range(100))
    trechos = chunking(texto, tamanho=30, overlap=10)
    assert len(trechos) > 2
    assert all(len(t.texto.split()) <= 45 for t in trechos)


def test_chunking_valida_parametros():
    with pytest.raises(ValueError):
        chunking("texto", tamanho=10, overlap=10)
    assert chunking("   ") == []
