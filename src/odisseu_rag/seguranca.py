"""Segurança do odisseu-rag: mascaramento, classificação e auditoria.

Três defesas simples e testáveis, pensadas para escritório:

1. **Mascaramento** de dados pessoais (CPF, CNPJ, e-mail, telefone,
   RG rotulado) antes de o texto entrar no índice — o que não entra
   não vaza em busca, prompt nem backup do índice. CPF/CNPJ só são
   mascarados com dígito verificador válido (formatado ou só dígitos),
   para não mutilar número de artigo, processo ou lei.
2. **Classificação** por documento: ``publico`` < ``interno`` <
   ``sigiloso``. A busca aceita um teto (``classificacao_max``) e o
   índice pode nascer "somente público", recusando documento interno/
   sigiloso — é a barreira entre o corpus de leis e a pasta do cliente.
3. **Auditoria** local opcional em JSONL: quem, quando, evento e o
   hash da pergunta — nunca o texto da pergunta nem do documento.

Isto reduz exposição; não substitui controle de acesso do sistema
operacional, criptografia de disco/backup nem o dever de sigilo
profissional. Ver SEGURANCA.md.
"""

from __future__ import annotations

import getpass
import hashlib
import json
import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path

NIVEIS = {"publico": 0, "interno": 1, "sigiloso": 2}


def nivel(classificacao: str) -> int:
    try:
        return NIVEIS[classificacao]
    except KeyError:
        raise ValueError(
            f"Classificação inválida: {classificacao!r} "
            f"(use uma de {sorted(NIVEIS)})") from None


def inferir_classificacao(caminho: str | Path) -> str:
    """Infere a classificação pelo nome das pastas do caminho.

    corpus/, corpus-leis/ e corpus-operacional/ são públicos por
    desenho; qualquer pasta com "privado"/"sigiloso" é sigilosa,
    "interno" é interna. Pasta desconhecida cai em ``interno`` —
    na dúvida, o padrão seguro é tratar como não público (e mascarar).
    """
    partes = [p.lower() for p in Path(caminho).parts]
    texto = "/".join(partes)
    if any(m in texto for m in ("privado", "sigiloso", "clientes")):
        return "sigiloso"
    if "interno" in texto:
        return "interno"
    if any(p in ("corpus", "corpus-leis", "corpus-operacional")
           for p in partes):
        return "publico"
    return "interno"


# -- mascaramento -------------------------------------------------------

def _cpf_valido(digitos: str) -> bool:
    if len(digitos) != 11 or len(set(digitos)) == 1:
        return False
    for pos in (9, 10):
        soma = sum(int(digitos[i]) * (pos + 1 - i) for i in range(pos))
        if (soma * 10) % 11 % 10 != int(digitos[pos]):
            return False
    return True


def _cnpj_valido(digitos: str) -> bool:
    if len(digitos) != 14 or len(set(digitos)) == 1:
        return False
    for pos, pesos in ((12, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]),
                       (13, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])):
        soma = sum(int(d) * p for d, p in zip(digitos, pesos))
        resto = soma % 11
        if (0 if resto < 2 else 11 - resto) != int(digitos[pos]):
            return False
    return True


_RE_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_RE_CNPJ_FMT = re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")
_RE_CPF_FMT = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
# RG só quando rotulado ("RG 12.345.678-9"), para não mascarar
# qualquer número pontuado de lei/artigo.
_RE_RG = re.compile(
    r"(?i)\b(RG|registro geral)\b(\s*(?:n[ºo.]?|numero|número)?\s*[:\-]?\s*)"
    r"(\d{1,2}\.?\d{3}\.?\d{3}[-.\s]?[\dXx])")
# Telefone BR: exige DDD entre parênteses, +55 ou celular 9xxxx-xxxx.
_RE_FONE = re.compile(
    r"(?:\+55[\s-]?)?(?:\(\d{2}\)[\s-]?|\b\d{2}[\s-])"
    r"(?:9\d{4}|\d{4})-\d{4}\b|\b9\d{4}-\d{4}\b")
_RE_DIGITOS = re.compile(r"(?<!\d)(\d{14}|\d{11})(?!\d)")


def mascarar_texto(texto: str) -> tuple[str, dict[str, int]]:
    """Mascara dados pessoais; devolve (texto, contagem por tipo)."""
    contagem: dict[str, int] = {}

    def trocar(tipo: str, marcador: str):
        def _sub(_m: re.Match) -> str:
            contagem[tipo] = contagem.get(tipo, 0) + 1
            return marcador
        return _sub

    texto = _RE_EMAIL.sub(trocar("email", "[E-MAIL MASCARADO]"), texto)

    def _cnpj(m: re.Match) -> str:
        if _cnpj_valido(re.sub(r"\D", "", m.group())):
            contagem["cnpj"] = contagem.get("cnpj", 0) + 1
            return "[CNPJ MASCARADO]"
        return m.group()

    def _cpf(m: re.Match) -> str:
        if _cpf_valido(re.sub(r"\D", "", m.group())):
            contagem["cpf"] = contagem.get("cpf", 0) + 1
            return "[CPF MASCARADO]"
        return m.group()

    texto = _RE_CNPJ_FMT.sub(_cnpj, texto)
    texto = _RE_CPF_FMT.sub(_cpf, texto)

    def _rg(m: re.Match) -> str:
        contagem["rg"] = contagem.get("rg", 0) + 1
        return f"{m.group(1)}{m.group(2)}[RG MASCARADO]"

    texto = _RE_RG.sub(_rg, texto)
    texto = _RE_FONE.sub(trocar("telefone", "[TELEFONE MASCARADO]"), texto)

    def _digitos(m: re.Match) -> str:
        d = m.group(1)
        if len(d) == 11 and _cpf_valido(d):
            contagem["cpf"] = contagem.get("cpf", 0) + 1
            return "[CPF MASCARADO]"
        if len(d) == 14 and _cnpj_valido(d):
            contagem["cnpj"] = contagem.get("cnpj", 0) + 1
            return "[CNPJ MASCARADO]"
        return d

    texto = _RE_DIGITOS.sub(_digitos, texto)
    return texto, contagem


# -- permissões e auditoria ----------------------------------------------

def restringir_permissoes(caminho: str | Path) -> bool:
    """chmod 600 onde suportado; False se não aplicável (ex.: :memory:)."""
    caminho = Path(caminho)
    if str(caminho) == ":memory:" or not caminho.exists():
        return False
    try:
        os.chmod(caminho, stat.S_IRUSR | stat.S_IWUSR)
        return True
    except OSError:
        return False


def registrar_auditoria(arquivo: str | Path, evento: str,
                        detalhe: dict | None = None) -> None:
    """Acrescenta uma linha JSONL de auditoria, sem texto sigiloso.

    A pergunta/consulta entra só como hash SHA-256 (``hash_consulta``),
    suficiente para correlacionar repetições sem guardar o conteúdo.
    """
    registro = {
        "quando": datetime.now(timezone.utc).isoformat(),
        "usuario": getpass.getuser(),
        "evento": evento,
        **(detalhe or {}),
    }
    arquivo = Path(arquivo)
    if arquivo.parent != Path("."):
        arquivo.parent.mkdir(parents=True, exist_ok=True)
    with arquivo.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(registro, ensure_ascii=False) + "\n")
    restringir_permissoes(arquivo)


def hash_consulta(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]
