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

from .ingest import Documento, ler_documento, listar_documentos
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
            "score": round(self.score, 4),
            "score_bm25": round(self.score_bm25, 4),
            "score_tfidf": round(self.score_tfidf, 4),
        }


class Indice:
    """Índice SQLite de trechos, idempotente por hash do documento."""

    def __init__(self, caminho: str | Path = "odisseu-rag.db",
                 tamanho_chunk: int = 120, overlap: int = 25):
        self.caminho = str(caminho)
        self.tamanho_chunk = tamanho_chunk
        self.overlap = overlap
        self._db = sqlite3.connect(self.caminho)
        self._db.row_factory = sqlite3.Row
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS documentos (
                hash TEXT PRIMARY KEY,
                caminho TEXT NOT NULL,
                titulo TEXT NOT NULL,
                total_trechos INTEGER NOT NULL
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
                tokens TEXT NOT NULL
            );
        """)
        self._db.commit()
        self._embedder = TfidfEmbedder()
        self._reajustar_idf()

    # -- indexação -----------------------------------------------------
    def indexar_documento(self, documento: Documento) -> dict:
        existente = self._db.execute(
            "SELECT hash FROM documentos WHERE hash = ?",
            (documento.hash,)).fetchone()
        if existente:
            return {"documento": documento.caminho, "status": "ja_indexado",
                    "trechos": 0}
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
                               json.dumps(tokenizar(trecho.texto))))
                posicao += 1
        self._db.execute(
            "INSERT INTO documentos VALUES (?, ?, ?, ?)",
            (documento.hash, documento.caminho, documento.titulo,
             len(linhas)))
        self._db.executemany(
            "INSERT INTO trechos (hash_documento, documento, titulo, "
            "pagina, posicao, texto, tokens) VALUES (?, ?, ?, ?, ?, ?, ?)",
            linhas)
        self._db.commit()
        self._reajustar_idf()
        return {"documento": documento.caminho, "status": "indexado",
                "trechos": len(linhas)}

    def indexar_pasta(self, pasta: str | Path) -> dict:
        resultados, erros = [], []
        for caminho in listar_documentos(pasta):
            try:
                resultados.append(
                    self.indexar_documento(ler_documento(caminho)))
            except (ValueError, RuntimeError, OSError) as exc:
                erros.append({"documento": str(caminho), "erro": str(exc)})
        return {
            "pasta": str(pasta),
            "indexados": sum(1 for r in resultados
                             if r["status"] == "indexado"),
            "ja_indexados": sum(1 for r in resultados
                                if r["status"] == "ja_indexado"),
            "trechos_novos": sum(r["trechos"] for r in resultados),
            "erros": erros,
            "detalhes": resultados,
        }

    # -- busca ---------------------------------------------------------
    def _reajustar_idf(self) -> None:
        linhas = self._db.execute("SELECT tokens FROM trechos").fetchall()
        self._embedder.ajustar([json.loads(l["tokens"]) for l in linhas])

    def buscar(self, consulta: str, k: int = 5,
               peso_bm25: float = 0.6) -> list[Trecho]:
        """Busca híbrida: BM25 (termo exato) + cosseno TF-IDF."""
        tokens_consulta = tokenizar(consulta)
        if not tokens_consulta:
            return []
        linhas = self._db.execute("SELECT * FROM trechos").fetchall()
        if not linhas:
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
            resultados.append(Trecho(
                documento=linha["documento"], titulo=linha["titulo"],
                pagina=linha["pagina"], posicao=linha["posicao"],
                texto=linha["texto"], score=score,
                score_bm25=bm25 / max_bm25, score_tfidf=tfidf))
        resultados.sort(key=lambda t: t.score, reverse=True)
        return resultados[:k]

    # -- metadados -----------------------------------------------------
    def listar_documentos(self) -> list[dict]:
        linhas = self._db.execute(
            "SELECT caminho, titulo, total_trechos FROM documentos "
            "ORDER BY titulo").fetchall()
        return [dict(l) for l in linhas]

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
            "tamanho_chunk_palavras": self.tamanho_chunk,
            "overlap_palavras": self.overlap,
        }

    def fechar(self) -> None:
        self._db.close()
