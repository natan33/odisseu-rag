"""Ingestão de documentos .txt/.md/.pdf com metadados e hash de conteúdo.

O hash (SHA-256 do texto extraído) é a chave de idempotência: indexar
a mesma pasta duas vezes não duplica nada, e um documento alterado
substitui a versão anterior.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

EXTENSOES = {".txt", ".md", ".markdown", ".pdf"}


@dataclass
class Pagina:
    numero: int | None  # None para txt/md (sem paginação)
    texto: str


@dataclass
class Documento:
    caminho: str
    titulo: str
    paginas: list[Pagina] = field(default_factory=list)

    @property
    def texto(self) -> str:
        return "\n\n".join(p.texto for p in self.paginas)

    @property
    def hash(self) -> str:
        return hashlib.sha256(self.texto.encode("utf-8")).hexdigest()


def _titulo_de(texto: str, caminho: Path) -> str:
    for linha in texto.splitlines():
        linha = linha.strip().lstrip("#").strip()
        if linha:
            return linha[:120]
    return caminho.stem


def ler_documento(caminho: str | Path) -> Documento:
    caminho = Path(caminho)
    extensao = caminho.suffix.lower()
    if extensao not in EXTENSOES:
        raise ValueError(f"Extensão não suportada: {extensao} "
                         f"(suportadas: {sorted(EXTENSOES)})")
    if extensao == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError(
                'PDF requer o extra opcional: pip install '
                '"odisseu-rag[pdf]" (pypdf).') from exc
        leitor = PdfReader(str(caminho))
        paginas = [Pagina(numero=i + 1, texto=(pagina.extract_text() or ""))
                   for i, pagina in enumerate(leitor.pages)]
        paginas = [p for p in paginas if p.texto.strip()]
        if not paginas:
            raise ValueError(f"Nenhum texto extraível de {caminho.name} "
                             "(PDF escaneado precisa de OCR antes).")
        return Documento(caminho=str(caminho),
                         titulo=_titulo_de(paginas[0].texto, caminho),
                         paginas=paginas)
    texto = caminho.read_text(encoding="utf-8", errors="replace")
    return Documento(caminho=str(caminho),
                     titulo=_titulo_de(texto, caminho),
                     paginas=[Pagina(numero=None, texto=texto)])


def listar_documentos(pasta: str | Path) -> list[Path]:
    pasta = Path(pasta)
    if pasta.is_file():
        return [pasta]
    if not pasta.is_dir():
        raise ValueError(f"Pasta não encontrada: {pasta}")
    return sorted(p for p in pasta.rglob("*")
                  if p.is_file() and p.suffix.lower() in EXTENSOES)
