"""Servidor MCP (stdio) do odisseu-rag.

Uso: `odisseu-rag-mcp` ou `python -m odisseu_rag.server`.
O índice fica em ODISSEU_RAG_DB (padrão: ./odisseu-rag.db).
"""

from __future__ import annotations

import os

try:  # SDK MCP 2.x
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # SDK MCP 1.x
    from mcp.server.fastmcp import FastMCP

from .answer import perguntar as _perguntar
from .index import Indice

mcp = FastMCP("odisseu-rag")
_indice: Indice | None = None


def _obter_indice() -> Indice:
    global _indice
    if _indice is None:
        _indice = Indice(os.environ.get("ODISSEU_RAG_DB", "odisseu-rag.db"))
    return _indice


@mcp.tool()
def indexar_documentos(pasta: str) -> dict:
    """Indexa .txt/.md/.pdf de uma pasta local (idempotente por hash)."""
    return _obter_indice().indexar_pasta(pasta)


@mcp.tool()
def buscar_trechos(consulta: str, k: int = 5) -> dict:
    """Busca híbrida BM25+TF-IDF; devolve trechos com citação e scores."""
    trechos = _obter_indice().buscar(consulta, k=max(1, min(k, 20)))
    return {"consulta": consulta,
            "trechos": [t.para_dict() for t in trechos]}


@mcp.tool()
def perguntar(pergunta: str, k: int = 5) -> dict:
    """Responde com citações; sem fonte recuperada, não responde.

    Com ODISSEU_OLLAMA_URL, gera com modelo local; sem, devolve os
    trechos e o prompt pronto (modo extrativo, sem inventar)."""
    return _perguntar(_obter_indice(), pergunta, k=max(1, min(k, 20)))


@mcp.tool()
def listar_documentos() -> dict:
    """Lista os documentos indexados e quantos trechos cada um gerou."""
    return {"documentos": _obter_indice().listar_documentos()}


@mcp.tool()
def estatisticas_indice() -> dict:
    """Totais do índice: documentos, trechos, vocabulário e embedder."""
    return _obter_indice().estatisticas()


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
