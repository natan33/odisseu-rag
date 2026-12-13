"""Índice persistente (SQLite) com busca híbrida BM25 + TF-IDF.

Por que híbrida e local? BM25 é excelente para termos exatos do
juridiquês ("conclusão", "intimação", número de artigo); o cosseno
TF-IDF captura proximidade de vocabulário. Combinados e normalizados,
dão um baseline forte, gratuito, offline e explicável — sem baixar
modelo neural nem mandar documento para API paga. A interface
`Embedder` permite plugar embeddings neurais depois (extra opcional
sentence-transformers) sem mudar o resto do sistema.
"""

from __future__ import annotations

import json
import math
import sqlite3
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .ingest import Documento, Pagina, ler_documento, listar_documentos
from .seguranca import (hash_consulta, inferir_classificacao,
                        mascarar_texto, nivel, registrar_auditoria,
                        restringir_permissoes)
from .text import chunking, tokenizar


class Embedder(Protocol):
    """Contrato para embedders plugáveis (neural ou esparso)."""

    nome: str

    def vetorizar(self, textos: list[str]) -> list[dict[str, float]]:
        ...


class TfidfEmbedder:
    """Embedder esparso TF-IDF em stdlib, ajustado ao corpus indexado."""

    nome = "tfidf-local"

    def __init__(self) -> None:
        self.idf: dict[str, float] = {}

    def ajustar(self, documentos_tokens: list[list[str]]) -> None:
        total = len(documentos_tokens)
        frequencia_documento: Counter[str] = Counter()
        for tokens in documentos_tokens:
            frequencia_documento.update(set(tokens))
        self.idf = {
            termo: math.log(1 + (total - df + 0.5) / (df + 0.5)) + 1
            for termo, df in frequencia_documento.items()
        }

    def vetorizar(self, textos: list[str]) -> list[dict[str, float]]:
        vetores = []
        for texto in textos:
            contagem = Counter(tokenizar(texto))
            vetor = {termo: (1 + math.log(n)) * self.idf.get(termo, 1.0)
                     for termo, n in contagem.items()}
            norma = math.sqrt(sum(v * v for v in vetor.values())) or 1.0
            vetores.append({t: v / norma for t, v in vetor.items()})
        return vetores


def _cosseno(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(valor * b.get(termo, 0.0) for termo, valor in a.items())


@dataclass
class Trecho:
    documento: str
    titulo: str
    pagina: int | None
    posicao: int
    texto: str
    score: float = 0.0
    score_bm25: float = 0.0
    score_tfidf: float = 0.0
    classificacao: str = "publico"

    def citacao(self) -> str:
        pagina = f", p. {self.pagina}" if self.pagina else ""
        return f"[{self.titulo}{pagina} — {Path(self.documento).name}]"

    def para_dict(self) -> dict:
        return {
            "documento": self.documento,
            "titulo": self.titulo,
            "pagina": self.pagina,
            "posicao": self.posicao,
            "texto": self.texto,
            "citacao": self.citacao(),
            "classificacao": self.classificacao,
            "score": round(self.score, 4),
            "score_bm25": round(self.score_bm25, 4),
            "score_tfidf": round(self.score_tfidf, 4),
        }


class Indice:
    """Índice SQLite de trechos, idempotente por hash do documento.

    Segurança: o arquivo do índice nasce com permissão 600 (só o dono
    lê/escreve, onde o SO suporta). ``classificacao_maxima`` pode
    travar o índice como somente-público: documento interno/sigiloso
    é recusado na indexação. O teto fica gravado no próprio banco e
    vale nas aberturas seguintes. ``auditoria`` é um caminho JSONL
    opcional (ver seguranca.registrar_auditoria).
    """

    def __init__(self, caminho: str | Path = "odisseu-rag.db",
                 tamanho_chunk: int = 120, overlap: int = 25,
                 classificacao_maxima: str | None = None,
                 auditoria: str | Path | None = None):
        self.caminho = str(caminho)
        self.tamanho_chunk = tamanho_chunk
        self.overlap = overlap
        self.auditoria = str(auditoria) if auditoria else None
        self._classificacao_maxima_pedida = classificacao_maxima
        self._db = sqlite3.connect(self.caminho)
        self._db.row_factory = sqlite3.Row
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS documentos (
                hash TEXT PRIMARY KEY,
                caminho TEXT NOT NULL,
                titulo TEXT NOT NULL,
                total_trechos INTEGER NOT NULL,
                classificacao TEXT NOT NULL DEFAULT 'publico',
                mascarados TEXT NOT NULL DEFAULT '{}'
            );
            CREATE TABLE IF NOT EXISTS trechos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hash_documento TEXT NOT NULL
                    REFERENCES documentos(hash) ON DELETE CASCADE,
                documento TEXT NOT NULL,
                titulo TEXT NOT NULL,
                pagina INTEGER,
                posicao INTEGER NOT NULL,
                texto TEXT NOT NULL,
                tokens TEXT NOT NULL,
                classificacao TEXT NOT NULL DEFAULT 'publico'
            );
            CREATE TABLE IF NOT EXISTS meta (
                chave TEXT PRIMARY KEY,
                valor TEXT NOT NULL
            );
        """)
        # Migração de bancos criados antes da v0.3.0.
        for tabela, coluna, ddl in (
                ("documentos", "classificacao",
                 "TEXT NOT NULL DEFAULT 'publico'"),
                ("documentos", "mascarados",
                 "TEXT NOT NULL DEFAULT '{}'"),
                ("trechos", "classificacao",
                 "TEXT NOT NULL DEFAULT 'publico'")):
            existentes = {l["name"] for l in self._db.execute(
                f"PRAGMA table_info({tabela})")}
            if coluna not in existentes:
                self._db.execute(
                    f"ALTER TABLE {tabela} ADD COLUMN {coluna} {ddl}")
        gravado = self._db.execute(
            "SELECT valor FROM meta WHERE chave = 'classificacao_maxima'"
        ).fetchone()
        if gravado:
            self.classificacao_maxima = gravado["valor"]
        else:
            self.classificacao_maxima = (
                self._classificacao_maxima_pedida or "sigiloso")
            nivel(self.classificacao_maxima)  # valida
            self._db.execute(
                "INSERT INTO meta VALUES ('classificacao_maxima', ?)",
                (self.classificacao_maxima,))
        self._db.commit()
        restringir_permissoes(self.caminho)
        self._embedder = TfidfEmbedder()
        self._reajustar_idf()

    def _auditar(self, evento: str, detalhe: dict) -> None:
        if self.auditoria:
            registrar_auditoria(self.auditoria, evento, detalhe)

    # -- indexação -----------------------------------------------------
    def indexar_documento(self, documento: Documento,
                          classificacao: str | None = None,
                          mascarar: bool | None = None) -> dict:
        """Indexa um documento com classificação e mascaramento.

        Classificação: explícita ou inferida da pasta (corpus público
        x corpus-privado). Mascaramento: por padrão LIGADO para
        interno/sigiloso e desligado para público (lei pública não se
        mutila); ``mascarar=True/False`` força. O mascaramento acontece
        ANTES do hash/chunking: dado pessoal não entra no índice.
        """
        classificacao = classificacao or inferir_classificacao(
            documento.caminho)
        if nivel(classificacao) > nivel(self.classificacao_maxima):
            raise ValueError(
                f"Documento {classificacao} recusado: este índice é "
                f"somente até '{self.classificacao_maxima}'. Use um "
                "índice separado (--db) para material não público.")
        if mascarar is None:
            mascarar = classificacao != "publico"
        mascarados: dict[str, int] = {}
        if mascarar:
            paginas = []
            for pagina in documento.paginas:
                texto, contagem = mascarar_texto(pagina.texto)
                for tipo, n in contagem.items():
                    mascarados[tipo] = mascarados.get(tipo, 0) + n
                paginas.append(Pagina(numero=pagina.numero, texto=texto))
            titulo, _ = mascarar_texto(documento.titulo)
            documento = Documento(caminho=documento.caminho,
                                  titulo=titulo, paginas=paginas)
        existente = self._db.execute(
            "SELECT hash, classificacao FROM documentos WHERE hash = ?",
            (documento.hash,)).fetchone()
        if existente:
            # Mesmo conteúdo reindexado com classificação maior: sobe
            # o nível guardado (nunca desce sozinho).
            if nivel(classificacao) > nivel(existente["classificacao"]):
                self._db.execute(
                    "UPDATE documentos SET classificacao = ? "
                    "WHERE hash = ?", (classificacao, documento.hash))
                self._db.execute(
                    "UPDATE trechos SET classificacao = ? "
                    "WHERE hash_documento = ?",
                    (classificacao, documento.hash))
                self._db.commit()
            return {"documento": documento.caminho, "status": "ja_indexado",
                    "trechos": 0, "classificacao": classificacao,
                    "mascarados": mascarados}
        # Mesmo caminho com conteúdo novo substitui a versão anterior.
        antigos = self._db.execute(
            "SELECT hash FROM documentos WHERE caminho = ?",
            (documento.caminho,)).fetchall()
        for antigo in antigos:
            self._db.execute("DELETE FROM trechos WHERE hash_documento = ?",
                             (antigo["hash"],))
            self._db.execute("DELETE FROM documentos WHERE hash = ?",
                             (antigo["hash"],))

        linhas = []
        posicao = 0
        for pagina in documento.paginas:
            for trecho in chunking(pagina.texto, self.tamanho_chunk,
                                   self.overlap):
                linhas.append((documento.hash, documento.caminho,
                               documento.titulo, pagina.numero, posicao,
                               trecho.texto,
                               json.dumps(tokenizar(trecho.texto)),
                               classificacao))
                posicao += 1
        self._db.execute(
            "INSERT INTO documentos (hash, caminho, titulo, "
            "total_trechos, classificacao, mascarados) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (documento.hash, documento.caminho, documento.titulo,
             len(linhas), classificacao, json.dumps(mascarados)))
        self._db.executemany(
            "INSERT INTO trechos (hash_documento, documento, titulo, "
            "pagina, posicao, texto, tokens, classificacao) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            linhas)
        self._db.commit()
        restringir_permissoes(self.caminho)
        self._reajustar_idf()
        return {"documento": documento.caminho, "status": "indexado",
                "trechos": len(linhas), "classificacao": classificacao,
                "mascarados": mascarados}

    def indexar_pasta(self, pasta: str | Path,
                      classificacao: str | None = None,
                      mascarar: bool | None = None) -> dict:
        resultados, erros = [], []
        for caminho in listar_documentos(pasta):
            try:
                resultados.append(self.indexar_documento(
                    ler_documento(caminho), classificacao=classificacao,
                    mascarar=mascarar))
            except (ValueError, RuntimeError, OSError) as exc:
                erros.append({"documento": str(caminho), "erro": str(exc)})
        total_mascarados: dict[str, int] = {}
        for r in resultados:
            for tipo, n in r.get("mascarados", {}).items():
                total_mascarados[tipo] = total_mascarados.get(tipo, 0) + n
        relatorio = {
            "pasta": str(pasta),
            "indexados": sum(1 for r in resultados
                             if r["status"] == "indexado"),
            "ja_indexados": sum(1 for r in resultados
                                if r["status"] == "ja_indexado"),
            "trechos_novos": sum(r["trechos"] for r in resultados),
            "mascarados": total_mascarados,
            "erros": erros,
            "detalhes": resultados,
        }
        self._auditar("indexacao", {
            "pasta": str(pasta),
            "classificacao": classificacao or inferir_classificacao(pasta),
            "indexados": relatorio["indexados"],
            "erros": len(erros),
            "mascarados": total_mascarados})
        return relatorio

    # -- busca ---------------------------------------------------------
    def _reajustar_idf(self) -> None:
        linhas = self._db.execute("SELECT tokens FROM trechos").fetchall()
        self._embedder.ajustar([json.loads(l["tokens"]) for l in linhas])

    def buscar(self, consulta: str, k: int = 5,
               peso_bm25: float = 0.6,
               classificacao_max: str = "sigiloso",
               mascarar_saida: bool = False) -> list[Trecho]:
        """Busca híbrida: BM25 (termo exato) + cosseno TF-IDF.

        ``classificacao_max`` é o teto de classificação devolvido
        (ex.: "publico" esconde interno/sigiloso mesmo se estiverem
        no mesmo índice). ``mascarar_saida`` mascara dados pessoais
        do texto devolvido, como segunda barreira.
        """
        teto = nivel(classificacao_max)
        tokens_consulta = tokenizar(consulta)
        if not tokens_consulta:
            return []
        linhas = [l for l in self._db.execute(
            "SELECT * FROM trechos").fetchall()
            if nivel(l["classificacao"]) <= teto]
        if not linhas:
            self._auditar("busca", {
                "hash_consulta": hash_consulta(consulta), "k": k,
                "classificacao_max": classificacao_max, "resultados": 0})
            return []

        documentos_tokens = [json.loads(l["tokens"]) for l in linhas]
        total = len(documentos_tokens)
        comprimento_medio = (sum(len(t) for t in documentos_tokens) / total
                             or 1.0)
        frequencia_documento: Counter[str] = Counter()
        for tokens in documentos_tokens:
            frequencia_documento.update(set(tokens))

        vetor_consulta = self._embedder.vetorizar([consulta])[0]
        vetores = self._embedder.vetorizar([l["texto"] for l in linhas])

        k1, b = 1.5, 0.75
        brutos: list[tuple[float, float, sqlite3.Row]] = []
        for linha, tokens, vetor in zip(linhas, documentos_tokens, vetores):
            contagem = Counter(tokens)
            bm25 = 0.0
            for termo in set(tokens_consulta):
                df = frequencia_documento.get(termo, 0)
                if not df or termo not in contagem:
                    continue
                idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
                tf = contagem[termo]
                bm25 += idf * tf * (k1 + 1) / (
                    tf + k1 * (1 - b + b * len(tokens) / comprimento_medio))
            brutos.append((bm25, _cosseno(vetor_consulta, vetor), linha))

        max_bm25 = max((bm for bm, _, _ in brutos), default=0.0) or 1.0
        resultados = []
        for bm25, tfidf, linha in brutos:
            score = peso_bm25 * (bm25 / max_bm25) + (1 - peso_bm25) * tfidf
            if score <= 0:
                continue
            texto = linha["texto"]
            if mascarar_saida:
                texto, _ = mascarar_texto(texto)
            resultados.append(Trecho(
                documento=linha["documento"], titulo=linha["titulo"],
                pagina=linha["pagina"], posicao=linha["posicao"],
                texto=texto, score=score,
                score_bm25=bm25 / max_bm25, score_tfidf=tfidf,
                classificacao=linha["classificacao"]))
        resultados.sort(key=lambda t: t.score, reverse=True)
        resultados = resultados[:k]
        self._auditar("busca", {
            "hash_consulta": hash_consulta(consulta), "k": k,
            "classificacao_max": classificacao_max,
            "resultados": len(resultados)})
        return resultados

    # -- metadados -----------------------------------------------------
    def listar_documentos(self) -> list[dict]:
        linhas = self._db.execute(
            "SELECT caminho, titulo, total_trechos, classificacao, "
            "mascarados FROM documentos ORDER BY titulo").fetchall()
        documentos = []
        for l in linhas:
            d = dict(l)
            d["mascarados"] = json.loads(d["mascarados"] or "{}")
            documentos.append(d)
        return documentos

    def estatisticas(self) -> dict:
        documentos = self._db.execute(
            "SELECT COUNT(*) c FROM documentos").fetchone()["c"]
        trechos = self._db.execute(
            "SELECT COUNT(*) c FROM trechos").fetchone()["c"]
        return {
            "documentos": documentos,
            "trechos": trechos,
            "vocabulario": len(self._embedder.idf),
            "embedder": self._embedder.nome,
            "indice": self.caminho,
            "classificacao_maxima": self.classificacao_maxima,
            "por_classificacao": {
                l["classificacao"]: l["c"] for l in self._db.execute(
                    "SELECT classificacao, COUNT(*) c FROM documentos "
                    "GROUP BY classificacao")},
            "tamanho_chunk_palavras": self.tamanho_chunk,
            "overlap_palavras": self.overlap,
        }

    def fechar(self) -> None:
        self._db.close()
