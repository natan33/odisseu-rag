"""Avaliação de recuperação: recall@k e MRR sobre perguntas douradas.

Cada pergunta dourada aponta o arquivo que deveria ser recuperado.
Recall@k = fração de perguntas com o arquivo esperado nos k primeiros
trechos; MRR = média de 1/posição do primeiro trecho do arquivo
esperado. Métricas honestas e reproduzíveis, sem LLM julgando.
"""

from __future__ import annotations

from pathlib import Path

from .index import Indice


def avaliar(indice: Indice, perguntas: list[dict], k: int = 3) -> dict:
    detalhes = []
    acertos = 0
    soma_rr = 0.0
    for item in perguntas:
        trechos = indice.buscar(item["pergunta"], k=k)
        posicao = None
        for i, trecho in enumerate(trechos, start=1):
            if Path(trecho.documento).name == item["arquivo_esperado"]:
                posicao = i
                break
        if posicao:
            acertos += 1
            soma_rr += 1 / posicao
        detalhes.append({
            "pergunta": item["pergunta"],
            "arquivo_esperado": item["arquivo_esperado"],
            "posicao": posicao,
            "recuperados": [Path(t.documento).name for t in trechos],
        })
    total = len(perguntas) or 1
    return {
        "perguntas": len(perguntas),
        "k": k,
        "recall_at_k": round(acertos / total, 4),
        "mrr": round(soma_rr / total, 4),
        "detalhes": detalhes,
    }
