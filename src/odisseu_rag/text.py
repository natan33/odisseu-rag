"""Tokenização em português e chunking que respeita a estrutura do texto.

Sem dependências: normalização Unicode (remove acentos), stopwords
básicas do português jurídico e divisão em trechos por parágrafos,
preferindo quebrar em fronteiras de artigo/seção quando elas existem.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

STOPWORDS = frozenset("""
a ao aos as ate com como da das de do dos e ela ele em entre era essa esse
esta este eu foi for foram ha isso ja lhe mais mas me mesmo muito na nao nas
no nos o os ou para pela pelas pelo pelos por qual quando que quem se sem ser
seu sua sao tambem tem ter um uma uns umas sobre apos antes durante onde
art artigo lei codigo inciso paragrafo alinea
""".split())

_TOKEN_RE = re.compile(r"[a-z0-9]+")
# Fronteiras naturais em texto jurídico: "Art. 5º", "Artigo 10", títulos Markdown.
_FRONTEIRA_RE = re.compile(
    r"(?=^(?:#{1,6}\s|Art\.?\s*\d+|Artigo\s+\d+|Capítulo\s|Seção\s))",
    re.MULTILINE | re.IGNORECASE,
)


def normalizar(texto: str) -> str:
    """Minúsculas sem acentos, para casar 'intimação' com 'intimacao'."""
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def tokenizar(texto: str, remover_stopwords: bool = True) -> list[str]:
    tokens = _TOKEN_RE.findall(normalizar(texto))
    if remover_stopwords:
        tokens = [t for t in tokens if t not in STOPWORDS and len(t) > 1]
    return tokens


@dataclass(frozen=True)
class Chunk:
    texto: str
    posicao: int  # ordem dentro do documento


def _dividir_grande(texto: str, tamanho: int, overlap: int) -> list[str]:
    """Janela deslizante por palavras para blocos maiores que o tamanho."""
    palavras = texto.split()
    if len(palavras) <= tamanho:
        return [texto]
    passo = max(1, tamanho - overlap)
    partes = []
    for inicio in range(0, len(palavras), passo):
        partes.append(" ".join(palavras[inicio:inicio + tamanho]))
        if inicio + tamanho >= len(palavras):
            break
    return partes


def chunking(texto: str, tamanho: int = 220, overlap: int = 40) -> list[Chunk]:
    """Divide em trechos de até `tamanho` palavras, com sobreposição.

    Estratégia: primeiro separa por fronteiras naturais (artigos,
    títulos), depois agrupa parágrafos até o tamanho alvo; blocos
    isolados maiores que o alvo são fatiados com overlap. Isso mantém
    cada trecho semanticamente coeso, o que melhora a citação.
    """
    if tamanho <= 0 or overlap < 0 or overlap >= tamanho:
        raise ValueError("tamanho deve ser > 0 e 0 <= overlap < tamanho")
    texto = texto.strip()
    if not texto:
        return []

    secoes = [s.strip() for s in _FRONTEIRA_RE.split(texto) if s.strip()]
    paragrafos: list[str] = []
    for secao in secoes:
        paragrafos.extend(p.strip() for p in re.split(r"\n\s*\n", secao)
                          if p.strip())

    trechos: list[str] = []
    atual: list[str] = []
    atual_palavras = 0

    def fechar() -> None:
        nonlocal atual, atual_palavras
        if atual:
            trechos.append("\n\n".join(atual))
            atual, atual_palavras = [], 0

    for paragrafo in paragrafos:
        n = len(paragrafo.split())
        if n > tamanho:
            fechar()
            trechos.extend(_dividir_grande(paragrafo, tamanho, overlap))
        elif atual_palavras + n > tamanho and atual:
            fechar()
            atual, atual_palavras = [paragrafo], n
        else:
            atual.append(paragrafo)
            atual_palavras += n
    fechar()

    # Overlap entre trechos vizinhos: prefixa o fim do anterior.
    if overlap and len(trechos) > 1:
        com_overlap = [trechos[0]]
        for anterior, trecho in zip(trechos, trechos[1:]):
            cauda = " ".join(anterior.split()[-overlap:])
            com_overlap.append(f"{cauda}\n\n{trecho}" if cauda else trecho)
        trechos = com_overlap

    return [Chunk(texto=t, posicao=i) for i, t in enumerate(trechos)]
