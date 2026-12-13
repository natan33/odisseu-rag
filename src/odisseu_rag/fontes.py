"""Catálogo e download de leis brasileiras em Markdown (fontes públicas).

Duas fontes prontas para RAG, com licenças diferentes — ver FONTES.md:

- ``lex`` (padrão): Lex-Vade-Mecum, CC BY 4.0 sobre organização/
  formatação; textos de lei são domínio público (Lei 9.610/1998,
  art. 8º, IV). Crédito obrigatório, gravado em ``ATRIBUICAO.md``.
- ``jurisforce``: compilação CC BY-NC 4.0 (**não comercial**). Por
  isso nada dela é embutido neste repositório: o download é opcional,
  local e acompanhado de aviso.

Os arquivos baixados vão para uma pasta local (``corpus-leis/`` por
padrão, ignorada pelo git) e são indexados com o comando normal.
Confira sempre o texto oficial vigente no Planalto antes de usar em
peça ou parecer: vigência/atualização não são garantidas aqui.
"""

from __future__ import annotations

import urllib.request
from dataclasses import dataclass
from pathlib import Path

_RAW = "https://raw.githubusercontent.com"

CREDITO_LEX = ("Lex Vade Mecum — Carlos Alexandre Albuquerque Oliveira "
               "(Lex Tecnologias)")
AVISO_JURISFORCE = (
    "AVISO DE LICENÇA: a compilação JurisForce é CC BY-NC 4.0 — uso "
    "NÃO COMERCIAL. Os arquivos baixados ficam só na sua máquina e "
    "não devem ser redistribuídos comercialmente. Textos de lei são "
    "domínio público; a restrição é sobre a compilação/organização.")


@dataclass(frozen=True)
class Lei:
    slug: str        # nome curto usado em --leis
    titulo: str
    caminho: str     # caminho do .md dentro do repositório da fonte

    @property
    def arquivo(self) -> str:
        return Path(self.caminho).name


@dataclass(frozen=True)
class Fonte:
    nome: str
    repositorio: str
    branch: str
    licenca: str
    leis: tuple[Lei, ...]

    def url(self, lei: Lei) -> str:
        return f"{_RAW}/{self.repositorio}/{self.branch}/{lei.caminho}"

    def buscar(self, slug: str) -> Lei:
        slug = slug.strip().lower()
        for lei in self.leis:
            if lei.slug == slug:
                return lei
        disponiveis = ", ".join(sorted(l.slug for l in self.leis))
        raise ValueError(f"Lei '{slug}' não está no catálogo da fonte "
                         f"{self.nome}. Disponíveis: {disponiveis}")


def _lex() -> Fonte:
    # Slugs conferidos na árvore do repositório (leis/<slug>/<slug>-completa.md).
    titulos = {
        "cdc": "Código de Defesa do Consumidor (Lei 8.078/1990)",
        "ced-oab": "Código de Ética e Disciplina da OAB",
        "clt": "Consolidação das Leis do Trabalho (Decreto-Lei 5.452/1943)",
        "codigo-civil": "Código Civil (Lei 10.406/2002)",
        "codigo-eleitoral": "Código Eleitoral (Lei 4.737/1965)",
        "codigo-penal": "Código Penal (Decreto-Lei 2.848/1940)",
        "constituicao-federal": "Constituição Federal de 1988",
        "cpc": "Código de Processo Civil (Lei 13.105/2015)",
        "cpm": "Código Penal Militar (Decreto-Lei 1.001/1969)",
        "cpp": "Código de Processo Penal (Decreto-Lei 3.689/1941)",
        "cppm": "Código de Processo Penal Militar (Decreto-Lei 1.002/1969)",
        "ctb": "Código de Trânsito Brasileiro (Lei 9.503/1997)",
        "ctm-belem": "Código Tributário do Município de Belém",
        "ctn": "Código Tributário Nacional (Lei 5.172/1966)",
        "estatuto-oab": "Estatuto da Advocacia e da OAB (Lei 8.906/1994)",
        "lei-8213": "Lei de Benefícios da Previdência Social (Lei 8.213/1991)",
        "lep": "Lei de Execução Penal (Lei 7.210/1984)",
        "lindb": "Lei de Introdução às Normas do Direito Brasileiro (Decreto-Lei 4.657/1942)",
        "nr-01": "Norma Regulamentadora NR-01 (MTE)",
        "portaria-mte-2041": "Portaria MTE 2.041",
        "trt8-precedentes": "Precedentes do TRT da 8ª Região",
        "tst-precedentes": "Precedentes do TST",
    }
    return Fonte(
        nome="lex",
        repositorio="oliveiracarlosadv/Lex-Vade-Mecum",
        branch="main",
        licenca="CC BY 4.0 (organização/formatação); textos de lei em "
                "domínio público (Lei 9.610/1998, art. 8º, IV)",
        leis=tuple(Lei(slug, titulo, f"leis/{slug}/{slug}-completa.md")
                   for slug, titulo in titulos.items()))


def _jurisforce() -> Fonte:
    # Arquivos conferidos em markdown/*.md do repositório.
    arquivos = {
        "acao-civil-publica": "acao-civil-publica-7347-1985.md",
        "acao-popular": "acao-popular-4717-1965.md",
        "clt": "clt-1943.md",
        "codigo-civil": "codigo-civil-2002.md",
        "cdc": "codigo-defesa-consumidor-1990.md",
        "codigo-eleitoral": "codigo-eleitoral-4737-1965.md",
        "codigo-florestal": "codigo-florestal-12651-2012.md",
        "codigo-penal": "codigo-penal-1940.md",
        "cpc": "codigo-processo-civil-2015.md",
        "cpp": "codigo-processo-penal-1941.md",
        "ctb": "codigo-transito-brasileiro-9503-1997.md",
        "ctn": "codigo-tributario-nacional-1966.md",
        "constituicao-federal": "constituicao-federal-1988.md",
        "ec-132-reforma-tributaria": "ec-132-2023-reforma-tributaria.md",
        "eca": "eca-1990.md",
        "estatuto-oab": "estatuto-oab-8906-1994.md",
        "juizados-especiais": "juizados-especiais-9099-1995.md",
        "juizados-especiais-federais": "juizados-especiais-federais-10259-2001.md",
        "juizados-fazenda-publica": "juizados-fazenda-publica-12153-2009.md",
        "lei-acesso-informacao": "lei-acesso-informacao-12527-2011.md",
        "lei-anticorrupcao": "lei-anticorrupcao-12846-2013.md",
        "lei-arbitragem": "lei-arbitragem-9307-1996.md",
        "lei-8213": "lei-beneficios-previdencia-8213-1991.md",
        "lei-crimes-ambientais": "lei-crimes-ambientais-9605-1998.md",
        "lei-direitos-autorais": "lei-direitos-autorais-9610-1998.md",
        "lei-drogas": "lei-drogas-11343-2006.md",
        "lep": "lei-execucao-penal-7210-1984.md",
        "lei-execucoes-fiscais": "lei-execucoes-fiscais-6830-1980.md",
        "lei-falencias": "lei-falencias-11101-2005.md",
        "lei-improbidade": "lei-improbidade-8429-1992.md",
        "lei-inquilinato": "lei-inquilinato-8245-1991.md",
        "lei-maria-da-penha": "lei-maria-da-penha-11340-2006.md",
        "lei-propriedade-industrial": "lei-propriedade-industrial-9279-1996.md",
        "lei-registros-publicos": "lei-registros-publicos-6015-1973.md",
        "lei-responsabilidade-fiscal": "lei-responsabilidade-fiscal-lc-101-2000.md",
        "lei-sociedades-anonimas": "lei-sociedades-anonimas-6404-1976.md",
        "lgpd": "lgpd-2018.md",
        "lindb": "lindb-1942.md",
        "mandado-seguranca": "mandado-seguranca-12016-2009.md",
        "marco-civil-internet": "marco-civil-internet-12965-2014.md",
        "nova-lei-licitacoes": "nova-lei-licitacoes-14133-2021.md",
        "processo-administrativo-federal": "processo-administrativo-federal-9784-1999.md",
        "reforma-tributaria-lc-214": "reforma-tributaria-lc-214-2025.md",
        "regime-juridico-servidores": "regime-juridico-servidores-8112-1990.md",
        "simples-nacional": "simples-nacional-lc-123-2006.md",
    }
    return Fonte(
        nome="jurisforce",
        repositorio="JurisForce/jurisforce-vade-mecum",
        branch="main",
        licenca="CC BY-NC 4.0 (compilação, uso não comercial)",
        leis=tuple(Lei(slug, slug.replace("-", " ").title(),
                       f"markdown/{arquivo}")
                   for slug, arquivo in arquivos.items()))


FONTES: dict[str, Fonte] = {"lex": _lex(), "jurisforce": _jurisforce()}


def obter_fonte(nome: str) -> Fonte:
    try:
        return FONTES[nome.strip().lower()]
    except KeyError:
        raise ValueError(f"Fonte desconhecida: {nome}. "
                         f"Disponíveis: {', '.join(sorted(FONTES))}") from None


def catalogo(nome_fonte: str = "lex") -> dict:
    fonte = obter_fonte(nome_fonte)
    return {
        "fonte": fonte.nome,
        "repositorio": f"https://github.com/{fonte.repositorio}",
        "licenca": fonte.licenca,
        "total": len(fonte.leis),
        "leis": [{"slug": lei.slug, "titulo": lei.titulo,
                  "arquivo": lei.arquivo, "url": fonte.url(lei)}
                 for lei in fonte.leis],
    }


def _baixar_url(url: str, timeout: float = 60.0) -> bytes:
    # User-Agent simples: alguns proxies derrubam UA com parênteses/acentos.
    ultimo_erro: Exception | None = None
    for _ in range(2):  # uma retentativa para falha transitória de rede
        try:
            requisicao = urllib.request.Request(
                url, headers={"User-Agent": "odisseu-rag/0.2"})
            partes = []
            with urllib.request.urlopen(requisicao,
                                        timeout=timeout) as resposta:
                while True:
                    bloco = resposta.read(65536)
                    if not bloco:
                        break
                    partes.append(bloco)
            return b"".join(partes)
        except Exception as exc:  # noqa: BLE001 - reerguido abaixo
            ultimo_erro = exc
    raise ultimo_erro  # type: ignore[misc]


def _atribuicao(fonte: Fonte, leis: list[Lei]) -> str:
    linhas = ["# Atribuição das leis baixadas", ""]
    if fonte.nome == "lex":
        linhas += [
            f"Crédito obrigatório (CC BY 4.0): **{CREDITO_LEX}**.",
            "",
            "Textos das leis: domínio público (Lei nº 9.610/1998, "
            "art. 8º, IV), transcritos do Planalto. Análises, "
            "organização e formatação: CC BY 4.0 do repositório "
            f"https://github.com/{fonte.repositorio}.",
        ]
    else:
        linhas += [AVISO_JURISFORCE, "",
                   f"Fonte: https://github.com/{fonte.repositorio} "
                   "(CC BY-NC 4.0)."]
    linhas += ["", "Confira sempre o texto oficial vigente no "
               "Planalto (https://www.planalto.gov.br) antes de usar "
               "em peça ou parecer; vigência não é garantida aqui.",
               "", "## Arquivos nesta pasta", ""]
    linhas += [f"- `{lei.arquivo}` — {lei.titulo} ({fonte.url(lei)})"
               for lei in leis]
    return "\n".join(linhas) + "\n"


def baixar_leis(slugs: list[str] | None = None, todas: bool = False,
                fonte_nome: str = "lex", destino: str | Path = "corpus-leis",
                forcar: bool = False, timeout: float = 60.0,
                baixar=None) -> dict:
    """Baixa leis em Markdown para `destino` (idempotente por conteúdo).

    `baixar(url) -> bytes` é injetável para testes offline.
    """
    fonte = obter_fonte(fonte_nome)
    if todas:
        leis = list(fonte.leis)
    elif slugs:
        leis = [fonte.buscar(s) for s in slugs]
    else:
        raise ValueError("Informe --leis cdc,cpc,... ou --todas "
                         "(ou --listar para ver o catálogo).")
    baixar = baixar or (lambda url: _baixar_url(url, timeout=timeout))
    pasta = Path(destino)
    pasta.mkdir(parents=True, exist_ok=True)

    relatorio = {"fonte": fonte.nome, "licenca": fonte.licenca,
                 "destino": str(pasta), "baixados": [], "ja_existiam": [],
                 "erros": []}
    if fonte.nome == "jurisforce":
        relatorio["aviso_licenca"] = AVISO_JURISFORCE
    for lei in leis:
        alvo = pasta / lei.arquivo
        try:
            conteudo = baixar(fonte.url(lei))
        except Exception as exc:  # erro de rede não derruba o lote
            relatorio["erros"].append({"slug": lei.slug, "erro": str(exc)})
            continue
        if alvo.exists() and not forcar and alvo.read_bytes() == conteudo:
            relatorio["ja_existiam"].append(
                {"slug": lei.slug, "arquivo": lei.arquivo,
                 "bytes": len(conteudo)})
            continue
        alvo.write_bytes(conteudo)
        relatorio["baixados"].append(
            {"slug": lei.slug, "titulo": lei.titulo,
             "arquivo": lei.arquivo, "bytes": len(conteudo),
             "url": fonte.url(lei)})
    (pasta / "ATRIBUICAO.md").write_text(
        _atribuicao(fonte, leis), encoding="utf-8")
    relatorio["atribuicao"] = str(pasta / "ATRIBUICAO.md")
    relatorio["proximo_passo"] = (f"odisseu-rag indexar {pasta}/ && "
                                  "odisseu-rag perguntar \"...\"")
    return relatorio
