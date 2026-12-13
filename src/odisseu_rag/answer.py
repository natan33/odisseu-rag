"""Resposta fundamentada: citações primeiro, geração opcional depois.

Regra do projeto: sem trecho recuperado, sem resposta. No modo
extrativo (padrão, sem LLM) devolvemos os trechos e o prompt montado,
sem inventar texto. Com ODISSEU_OLLAMA_URL configurado, um modelo
local via Ollama gera a resposta restrita aos trechos citados —
gratuito e sem chave paga.
"""

from __future__ import annotations

import json
import os
import urllib.request

from .index import Indice, Trecho

INSTRUCAO = (
    "Responda à pergunta usando SOMENTE os trechos abaixo. Cite a fonte "
    "de cada afirmação no formato [título, p. X — arquivo]. Se os "
    "trechos não forem suficientes, diga que não há base nos documentos "
    "indexados. Não invente artigo, prazo ou entendimento."
)


def montar_prompt(pergunta: str, trechos: list[Trecho]) -> str:
    blocos = "\n\n".join(
        f"Trecho {i + 1} {t.citacao()}:\n{t.texto}"
        for i, t in enumerate(trechos))
    return f"{INSTRUCAO}\n\n{blocos}\n\nPergunta: {pergunta}\nResposta:"


def _gerar_ollama(prompt: str, url: str, modelo: str,
                  timeout: float = 120.0) -> str:
    corpo = json.dumps({"model": modelo, "prompt": prompt,
                        "stream": False}).encode()
    req = urllib.request.Request(
        url.rstrip("/") + "/api/generate", data=corpo,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        dados = json.loads(resp.read().decode("utf-8"))
    return (dados.get("response") or "").strip()


def perguntar(indice: Indice, pergunta: str, k: int = 5,
              classificacao_max: str = "sigiloso",
              mascarar_saida: bool = False) -> dict:
    trechos = indice.buscar(pergunta, k=k,
                            classificacao_max=classificacao_max,
                            mascarar_saida=mascarar_saida)
    if not trechos:
        return {
            "pergunta": pergunta,
            "resposta": None,
            "modo": "sem_base",
            "aviso": "Nenhum trecho relevante nos documentos indexados; "
                     "sem fonte recuperada, o odisseu-rag não responde.",
            "trechos": [],
            "prompt": None,
        }
    prompt = montar_prompt(pergunta, trechos)
    url_ollama = os.environ.get("ODISSEU_OLLAMA_URL")
    if url_ollama:
        modelo = os.environ.get("ODISSEU_OLLAMA_MODELO", "llama3.1")
        try:
            resposta = _gerar_ollama(prompt, url_ollama, modelo)
            return {
                "pergunta": pergunta,
                "resposta": resposta,
                "modo": f"ollama:{modelo}",
                "aviso": "Resposta gerada por modelo local a partir dos "
                         "trechos citados; confira a fonte oficial.",
                "trechos": [t.para_dict() for t in trechos],
                "prompt": prompt,
            }
        except Exception as exc:  # cai para o extrativo, sem esconder
            aviso = (f"Ollama indisponível ({exc}); devolvendo modo "
                     "extrativo com os trechos e o prompt.")
    else:
        aviso = ("Modo extrativo (sem LLM): trechos recuperados e prompt "
                 "pronto para o seu modelo. Configure ODISSEU_OLLAMA_URL "
                 "para geração local gratuita.")
    return {
        "pergunta": pergunta,
        "resposta": None,
        "modo": "extrativo",
        "aviso": aviso,
        "trechos": [t.para_dict() for t in trechos],
        "prompt": prompt,
    }
