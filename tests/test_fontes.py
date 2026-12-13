"""Testes offline do catálogo/download de leis (download mockado)."""

import pytest

from odisseu_rag.fontes import (AVISO_JURISFORCE, CREDITO_LEX, baixar_leis,
                                catalogo, obter_fonte)


def test_catalogo_lex_slugs_e_urls():
    cat = catalogo("lex")
    slugs = {lei["slug"] for lei in cat["leis"]}
    assert {"cdc", "cpc", "codigo-civil", "constituicao-federal", "clt",
            "codigo-penal", "cpp", "ctb", "ctn", "lindb",
            "estatuto-oab"} <= slugs
    cdc = next(lei for lei in cat["leis"] if lei["slug"] == "cdc")
    assert cdc["url"] == ("https://raw.githubusercontent.com/"
                          "oliveiracarlosadv/Lex-Vade-Mecum/main/"
                          "leis/cdc/cdc-completa.md")
    assert "CC BY" in cat["licenca"]


def test_catalogo_jurisforce_arquivos_reais_e_licenca_nc():
    fonte = obter_fonte("jurisforce")
    assert fonte.buscar("cdc").arquivo == "codigo-defesa-consumidor-1990.md"
    assert fonte.buscar("lgpd").arquivo == "lgpd-2018.md"
    assert "BY-NC" in fonte.licenca
    assert len(fonte.leis) >= 40


def test_slug_desconhecido_lista_disponiveis():
    with pytest.raises(ValueError, match="cdc"):
        obter_fonte("lex").buscar("lei-que-nao-existe")


def test_baixar_mockado_idempotente_e_atribuicao(tmp_path):
    chamadas = []

    def baixar_fake(url):
        chamadas.append(url)
        return b"# Lei de teste\n\nArt. 1o texto ficticio.\n"

    destino = tmp_path / "corpus-leis"
    r1 = baixar_leis(slugs=["cdc"], destino=destino, baixar=baixar_fake)
    assert [b["arquivo"] for b in r1["baixados"]] == ["cdc-completa.md"]
    assert (destino / "cdc-completa.md").exists()
    atribuicao = (destino / "ATRIBUICAO.md").read_text(encoding="utf-8")
    assert CREDITO_LEX in atribuicao and "Planalto" in atribuicao

    r2 = baixar_leis(slugs=["cdc"], destino=destino, baixar=baixar_fake)
    assert r2["baixados"] == [] and len(r2["ja_existiam"]) == 1

    r3 = baixar_leis(slugs=["cdc"], destino=destino, forcar=True,
                     baixar=baixar_fake)
    assert len(r3["baixados"]) == 1


def test_baixar_jurisforce_avisa_nao_comercial(tmp_path):
    r = baixar_leis(slugs=["lgpd"], fonte_nome="jurisforce",
                    destino=tmp_path, baixar=lambda url: b"# LGPD\n")
    assert r["aviso_licenca"] == AVISO_JURISFORCE
    assert "NÃO COMERCIAL" in (tmp_path / "ATRIBUICAO.md").read_text(
        encoding="utf-8")


def test_erro_de_rede_nao_derruba_lote(tmp_path):
    def baixar_quebrado(url):
        if "cpc" in url:
            raise OSError("rede fora")
        return b"# CDC\n"

    r = baixar_leis(slugs=["cdc", "cpc"], destino=tmp_path,
                    baixar=baixar_quebrado)
    assert len(r["baixados"]) == 1 and len(r["erros"]) == 1


def test_sem_leis_nem_todas_erro_claro(tmp_path):
    with pytest.raises(ValueError, match="--leis"):
        baixar_leis(destino=tmp_path, baixar=lambda url: b"")
