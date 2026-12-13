import json
import os
import stat
from pathlib import Path

import pytest

from odisseu_rag.evaluate import avaliar
from odisseu_rag.index import Indice
from odisseu_rag.seguranca import inferir_classificacao, mascarar_texto

RAIZ = Path(__file__).parent.parent
# Dados fictícios com dígitos verificadores válidos.
TEXTO_CLIENTE = (
    "# Ficha fictícia\n\nCliente Exemplo, CPF 529.982.247-25, empresa "
    "CNPJ 11.222.333/0001-81, e-mail ana@exemplo.com.br, telefone "
    "(71) 99999-8888, RG nº 12.345.678-9. Processo de habilitação "
    "e diligência de certidão pendente.")


def test_mascarar_dados_pessoais():
    texto, contagem = mascarar_texto(TEXTO_CLIENTE)
    for original in ("529.982.247-25", "11.222.333/0001-81",
                     "ana@exemplo.com.br", "99999-8888", "12.345.678-9"):
        assert original not in texto
    assert contagem == {"email": 1, "cnpj": 1, "cpf": 1, "rg": 1,
                        "telefone": 1}


def test_mascarar_nao_mutila_lei_nem_processo():
    original = ("Art. 272, § 5º, do CPC; Lei nº 8.078/1990; processo "
                "8026256-83.2024.8.05.0001; número solto 12345678901 "
                "sem dígito verificador de CPF.")
    texto, contagem = mascarar_texto(original)
    assert texto == original
    assert contagem == {}


def test_inferir_classificacao():
    assert inferir_classificacao("corpus/nota.md") == "publico"
    assert inferir_classificacao("corpus-leis/cdc.md") == "publico"
    assert inferir_classificacao("corpus-operacional/guia.md") == "publico"
    assert inferir_classificacao("corpus-privado/cliente.md") == "sigiloso"
    assert inferir_classificacao("docs/nota.md") == "interno"


def _pasta_privada(tmp_path):
    pasta = tmp_path / "corpus-privado"
    pasta.mkdir()
    (pasta / "ficha.md").write_text(TEXTO_CLIENTE, encoding="utf-8")
    return pasta


def test_privado_mascara_por_padrao_e_filtro_esconde(tmp_path):
    idx = Indice(tmp_path / "t.db")
    relatorio = idx.indexar_pasta(_pasta_privada(tmp_path))
    assert relatorio["mascarados"]["cpf"] == 1
    assert relatorio["detalhes"][0]["classificacao"] == "sigiloso"
    trechos = idx.buscar("habilitação diligência certidão")
    assert trechos and "529.982.247-25" not in trechos[0].texto
    assert "[CPF MASCARADO]" in trechos[0].texto
    # Teto público esconde o sigiloso mesmo estando no mesmo índice.
    assert idx.buscar("habilitação diligência certidão",
                      classificacao_max="publico") == []
    idx.fechar()


def test_indice_somente_publico_recusa_privado(tmp_path):
    idx = Indice(tmp_path / "pub.db", classificacao_maxima="publico")
    relatorio = idx.indexar_pasta(_pasta_privada(tmp_path))
    assert relatorio["indexados"] == 0
    assert "recusado" in relatorio["erros"][0]["erro"]
    # E o teto persiste ao reabrir o banco.
    idx.fechar()
    idx2 = Indice(tmp_path / "pub.db")
    assert idx2.classificacao_maxima == "publico"
    idx2.fechar()


def test_permissoes_e_auditoria_sem_texto(tmp_path):
    db = tmp_path / "t.db"
    auditoria = tmp_path / "auditoria.jsonl"
    idx = Indice(db, auditoria=auditoria)
    idx.indexar_pasta(_pasta_privada(tmp_path))
    idx.buscar("pergunta sigilosa do cliente exemplo")
    idx.fechar()
    if os.name == "posix":
        assert stat.S_IMODE(db.stat().st_mode) == 0o600
        assert stat.S_IMODE(auditoria.stat().st_mode) == 0o600
    linhas = [json.loads(l) for l in
              auditoria.read_text(encoding="utf-8").splitlines()]
    assert [l["evento"] for l in linhas] == ["indexacao", "busca"]
    bruto = auditoria.read_text(encoding="utf-8")
    assert "pergunta sigilosa" not in bruto
    assert "529.982.247-25" not in bruto
    assert linhas[1]["hash_consulta"]


def test_mascarar_saida_segunda_barreira(tmp_path):
    pasta = tmp_path / "corpus-privado"
    pasta.mkdir()
    (pasta / "ficha.md").write_text(TEXTO_CLIENTE, encoding="utf-8")
    idx = Indice(tmp_path / "t.db")
    idx.indexar_pasta(pasta, mascarar=False)  # indexou cru, por decisão
    cru = idx.buscar("habilitação certidão")[0].texto
    assert "529.982.247-25" in cru
    limpo = idx.buscar("habilitação certidão",
                       mascarar_saida=True)[0].texto
    assert "529.982.247-25" not in limpo
    idx.fechar()


def test_corpus_operacional_recupera_checklist():
    idx = Indice(":memory:")
    idx.indexar_pasta(RAIZ / "corpus-operacional")
    perguntas = json.loads(
        (RAIZ / "eval" / "perguntas-operacionais.json")
        .read_text(encoding="utf-8"))
    resultado = avaliar(idx, perguntas, k=3)
    assert resultado["perguntas"] == 10
    assert resultado["recall_at_k"] == 1.0
    assert resultado["mrr"] >= 0.8
    topo = idx.buscar("exclusividade de intimações art. 272 nulidade")
    assert "checklist-habilitacao" in topo[0].documento
    idx.fechar()
