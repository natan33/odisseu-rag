"""CLI do odisseu-rag, para quem não usa MCP.

Exemplos:
    odisseu-rag indexar corpus/
    odisseu-rag buscar "o que é conclusão"
    odisseu-rag perguntar "qual o prazo de arrependimento na compra online?"
    odisseu-rag avaliar
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .answer import perguntar
from .evaluate import avaliar
from .index import Indice


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="odisseu-rag")
    parser.add_argument("--db", default=os.environ.get(
        "ODISSEU_RAG_DB", "odisseu-rag.db"))
    sub = parser.add_subparsers(dest="comando", required=True)

    p_indexar = sub.add_parser("indexar", help="indexar pasta de documentos")
    p_indexar.add_argument("pasta")

    p_buscar = sub.add_parser("buscar", help="buscar trechos")
    p_buscar.add_argument("consulta")
    p_buscar.add_argument("-k", type=int, default=5)

    p_perguntar = sub.add_parser("perguntar", help="perguntar com citações")
    p_perguntar.add_argument("pergunta")
    p_perguntar.add_argument("-k", type=int, default=5)

    sub.add_parser("documentos", help="listar documentos indexados")
    sub.add_parser("estatisticas", help="estatísticas do índice")

    p_avaliar = sub.add_parser("avaliar", help="recall@k e MRR no corpus")
    p_avaliar.add_argument("--corpus", default="corpus")
    p_avaliar.add_argument("--perguntas",
                           default="eval/perguntas-douradas.json")
    p_avaliar.add_argument("-k", type=int, default=3)

    args = parser.parse_args(argv)
    indice = Indice(args.db)
    try:
        if args.comando == "indexar":
            resultado = indice.indexar_pasta(args.pasta)
        elif args.comando == "buscar":
            resultado = {"trechos": [t.para_dict() for t in
                                     indice.buscar(args.consulta, k=args.k)]}
        elif args.comando == "perguntar":
            resultado = perguntar(indice, args.pergunta, k=args.k)
        elif args.comando == "documentos":
            resultado = {"documentos": indice.listar_documentos()}
        elif args.comando == "estatisticas":
            resultado = indice.estatisticas()
        elif args.comando == "avaliar":
            indice.indexar_pasta(args.corpus)
            perguntas = json.loads(
                Path(args.perguntas).read_text(encoding="utf-8"))
            resultado = avaliar(indice, perguntas, k=args.k)
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
        return 0
    finally:
        indice.fechar()


if __name__ == "__main__":
    sys.exit(main())
