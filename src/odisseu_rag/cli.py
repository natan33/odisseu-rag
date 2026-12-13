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
from .fontes import baixar_leis, catalogo
from .index import Indice


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="odisseu-rag")
    parser.add_argument("--db", default=os.environ.get(
        "ODISSEU_RAG_DB", "odisseu-rag.db"))
    parser.add_argument(
        "--auditoria", default=os.environ.get("ODISSEU_RAG_AUDITORIA"),
        help="arquivo JSONL de auditoria local (sem texto de consulta)")
    parser.add_argument(
        "--somente-publico", action="store_true",
        help="cria o índice travado como somente-público (recusa "
             "documento interno/sigiloso); vale na criação do banco")
    sub = parser.add_subparsers(dest="comando", required=True)

    p_indexar = sub.add_parser("indexar", help="indexar pasta de documentos")
    p_indexar.add_argument("pasta")
    p_indexar.add_argument(
        "--classificacao", choices=["publico", "interno", "sigiloso"],
        help="classificação dos documentos (padrão: inferir da pasta; "
             "corpus-privado = sigiloso, pasta desconhecida = interno)")
    mascara = p_indexar.add_mutually_exclusive_group()
    mascara.add_argument(
        "--mascarar", dest="mascarar", action="store_true", default=None,
        help="mascarar CPF/CNPJ/e-mail/telefone/RG na ingestão")
    mascara.add_argument(
        "--sem-mascarar", dest="mascarar", action="store_false",
        help="não mascarar (padrão já é não mascarar corpus público; "
             "interno/sigiloso mascaram por padrão)")

    p_buscar = sub.add_parser("buscar", help="buscar trechos")
    p_buscar.add_argument("consulta")
    p_buscar.add_argument("-k", type=int, default=5)
    p_buscar.add_argument(
        "--classificacao-max",
        choices=["publico", "interno", "sigiloso"],
        default=os.environ.get("ODISSEU_RAG_CLASSIFICACAO_MAX",
                               "sigiloso"),
        help="teto de classificação devolvido na busca")
    p_buscar.add_argument(
        "--mascarar-saida", action="store_true",
        help="mascarar dados pessoais também no texto devolvido")

    p_perguntar = sub.add_parser("perguntar", help="perguntar com citações")
    p_perguntar.add_argument("pergunta")
    p_perguntar.add_argument("-k", type=int, default=5)
    p_perguntar.add_argument(
        "--classificacao-max",
        choices=["publico", "interno", "sigiloso"],
        default=os.environ.get("ODISSEU_RAG_CLASSIFICACAO_MAX",
                               "sigiloso"),
        help="teto de classificação devolvido na busca")
    p_perguntar.add_argument(
        "--mascarar-saida", action="store_true",
        help="mascarar dados pessoais também no texto devolvido")

    sub.add_parser("documentos", help="listar documentos indexados")
    sub.add_parser("estatisticas", help="estatísticas do índice")

    p_baixar = sub.add_parser(
        "baixar-leis", help="baixar leis brasileiras em Markdown (fontes públicas)")
    p_baixar.add_argument("--leis", help="slugs separados por vírgula: cdc,cpc,clt")
    p_baixar.add_argument("--todas", action="store_true", help="baixar o catálogo inteiro da fonte")
    p_baixar.add_argument("--fonte", default="lex", choices=["lex", "jurisforce"],
                          help="lex = CC BY (padrão); jurisforce = CC BY-NC, não comercial")
    p_baixar.add_argument("--destino", default="corpus-leis")
    p_baixar.add_argument("--forcar", action="store_true", help="rebaixar mesmo se igual")
    p_baixar.add_argument("--listar", action="store_true", help="só listar o catálogo da fonte")

    p_avaliar = sub.add_parser("avaliar", help="recall@k e MRR no corpus")
    p_avaliar.add_argument("--corpus", default="corpus")
    p_avaliar.add_argument("--perguntas",
                           default="eval/perguntas-douradas.json")
    p_avaliar.add_argument("-k", type=int, default=3)

    args = parser.parse_args(argv)
    if args.comando == "baixar-leis":
        if args.listar:
            resultado = catalogo(args.fonte)
        else:
            slugs = ([s.strip() for s in args.leis.split(",") if s.strip()]
                     if args.leis else None)
            try:
                resultado = baixar_leis(slugs=slugs, todas=args.todas,
                                        fonte_nome=args.fonte,
                                        destino=args.destino,
                                        forcar=args.forcar)
            except ValueError as exc:
                parser.error(str(exc))
        if resultado.get("aviso_licenca"):
            print(resultado["aviso_licenca"], file=sys.stderr)
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
        return 1 if resultado.get("erros") else 0
    indice = Indice(
        args.db,
        classificacao_maxima="publico" if args.somente_publico else None,
        auditoria=args.auditoria)
    try:
        if args.comando == "indexar":
            resultado = indice.indexar_pasta(
                args.pasta, classificacao=args.classificacao,
                mascarar=args.mascarar)
        elif args.comando == "buscar":
            resultado = {"trechos": [t.para_dict() for t in indice.buscar(
                args.consulta, k=args.k,
                classificacao_max=args.classificacao_max,
                mascarar_saida=args.mascarar_saida)]}
        elif args.comando == "perguntar":
            resultado = perguntar(
                indice, args.pergunta, k=args.k,
                classificacao_max=args.classificacao_max,
                mascarar_saida=args.mascarar_saida)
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
