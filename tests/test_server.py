import asyncio


def test_mcp_lista_tools():
    from odisseu_rag.server import mcp

    tools = asyncio.run(mcp.list_tools())
    nomes = {t.name for t in tools}
    assert nomes == {"indexar_documentos", "buscar_trechos", "perguntar",
                     "listar_documentos", "estatisticas_indice", "baixar_leis"}
