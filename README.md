# odisseu-rag

RAG jurídico em Python sobre documentos públicos, **100% gratuito e
local por padrão**: sem chave paga, sem mandar documento para API de
terceiro e sem baixar modelo pesado para funcionar.

Companheiro do [odisseu-jud-mcp](https://github.com/natan33/odisseu-jud-mcp):
lá o agente consulta o andamento do processo; aqui ele responde com
base em documentos, **citando a fonte** — e, sem trecho recuperado,
não responde.

## Como rodar (3 comandos)

```bash
pip install .
odisseu-rag indexar corpus/
odisseu-rag perguntar "qual o prazo para desistir de compra feita pela internet?"
```

### Com leis brasileiras de verdade

O corpus de exemplo é só o começo. O comando `baixar-leis` baixa
leis em Markdown de fontes públicas (ver [FONTES.md](FONTES.md) para
conteúdo e licenças de cada uma):

```bash
odisseu-rag baixar-leis --leis cdc,cpc      # fonte padrão: Lex Vade Mecum (CC BY)
odisseu-rag indexar corpus-leis/
odisseu-rag perguntar "qual o prazo para desistir de compra fora do estabelecimento?"
# → recupera o art. 49 do CDC, com citação [cdc-completa.md] e scores
```

São 22 normas no catálogo padrão (CF/88, Código Civil, CLT, Código
Penal, CTB, CTN, LINDB, Estatuto da OAB...) e 45 na fonte opcional
JurisForce (CC BY-NC, uso não comercial — o comando avisa). Os
arquivos baixados ficam em `corpus-leis/` (fora do git), com o
crédito da fonte em `ATRIBUICAO.md`. Confira sempre o texto oficial
vigente no Planalto antes de usar em peça ou parecer.

### Uso em escritório: habilitação e diligências

Além das leis, o RAG serve para o conhecimento operacional do
escritório — o que conferir antes de habilitar advogado num processo
e como conduzir diligências sem perder prazo. O corpus de exemplo
traz guias originais e modelos fictícios (nenhum dado real):

```bash
odisseu-rag indexar corpus-operacional/
odisseu-rag perguntar "como pedir exclusividade de intimações sem risco de nulidade?"
odisseu-rag perguntar "mandado parado com o oficial de justiça: como cobrar?"
```

- `corpus-operacional/checklist-habilitacao-processo.md` —
  procuração e poderes especiais (CPC art. 105), documentos PF/PJ e
  comprovação de poderes de quem assina, substabelecimento com/sem
  reserva, cadastramento no PJe/eproc/Projudi, exclusividade de
  intimações (CPC art. 272, § 5º), conferência pós-protocolo,
  habilitação de herdeiros e erros comuns.
- `corpus-operacional/guia-diligencias-processuais.md` — tipos de
  diligência (carga/vista, cópia, certidão, desarquivamento,
  mandado, carta precatória, penhora/avaliação, audiência), como
  pedir cada uma, prazos em dias úteis (CPC art. 219) e DJEN,
  controle de prazo fatal, registro da diligência e escalonamento
  (corregedoria/CNJ) quando trava.
- `corpus-operacional/modelo-peticao-habilitacao.md` e
  `modelo-substabelecimento.md` — modelos **fictícios** com
  placeholders `{{campo}}`, para revisar com advogado.

Troque pelos procedimentos reais do seu escritório numa pasta
própria — e, se houver dado de cliente, leia a seção de segurança
antes de indexar.

### Segurança: público separado do sigiloso

Documento de cliente não pode cair no mesmo índice das leis nem
vazar em prompt. O que já vem implementado (detalhes e
responsabilidades em [SEGURANCA.md](SEGURANCA.md)):

```bash
# índice de leis/guias, travado como somente-público:
odisseu-rag --db publico.db --somente-publico indexar corpus-operacional/
# material de cliente: pasta própria, índice próprio, auditoria ligada:
odisseu-rag --db privado.db --auditoria auditoria.jsonl indexar corpus-privado/
odisseu-rag --db privado.db buscar "certidão pendente" --classificacao-max sigiloso
```

- **Mascaramento** de CPF/CNPJ/e-mail/telefone/RG na ingestão,
  ligado por padrão para documento interno/sigiloso e desligado para
  público, com contagem de itens mascarados no relatório.
- **Classificação** público/interno/sigiloso inferida da pasta ou
  forçada com `--classificacao`; busca com teto
  `--classificacao-max`; índice somente-público recusa material
  não público.
- Índice e log de auditoria com permissão `600`; auditoria grava
  quem/quando/evento e o hash da consulta, nunca o texto.
- `corpus-privado/` fora do git. Geração continua local (Ollama) ou
  extrativa: nada de documento de cliente em LLM de nuvem sem
  avaliação — ver [SEGURANCA.md](SEGURANCA.md).

Para usar como servidor MCP (Claude, Cursor, IDEs compatíveis):

```bash
odisseu-rag-mcp
```

## Exemplo

Pergunta: *“qual o prazo para desistir de compra feita pela internet?”*

Trecho recuperado em primeiro lugar, com citação e scores explicados:

> Nas compras realizadas fora do estabelecimento comercial, como pela
> internet ou por telefone, o consumidor pode desistir do contrato no
> prazo de sete dias a contar da assinatura ou do recebimento do
> produto ou serviço.
> — [Direitos básicos do consumidor — resumo — direitos-consumidor-resumo.md]
> (score híbrido 0,65 = BM25 1,00 × 0,6 + TF-IDF 0,12 × 0,4)

Sem LLM configurado, o modo é **extrativo**: devolve os trechos e o
prompt pronto, sem inventar resposta. Com um modelo local gratuito
via [Ollama](https://ollama.com), a geração é restrita aos trechos:

```bash
ODISSEU_OLLAMA_URL=http://localhost:11434 ODISSEU_OLLAMA_MODELO=llama3.1 \
  odisseu-rag perguntar "o que significa conclusão no processo?"
```

## Arquitetura

```mermaid
flowchart LR
    A[Documentos .txt/.md/.pdf] --> B[Ingestão + hash]
    B --> C[Chunking por artigo/parágrafo]
    C --> D[(SQLite local)]
    E[Pergunta] --> F[Busca híbrida BM25 + TF-IDF]
    D --> F
    F --> G[Trechos com citação e scores]
    G --> H{LLM local?}
    H -->|Ollama| I[Resposta fundamentada]
    H -->|sem LLM| J[Modo extrativo + prompt pronto]
```

- **Ingestão** (`ingest.py`): `.txt`, `.md` e `.pdf` (extra `[pdf]`,
  pypdf), com título, página e hash SHA-256 do conteúdo. Reindexar é
  idempotente; documento alterado substitui a versão anterior.
- **Chunking** (`text.py`): trechos de ~120 palavras com overlap de
  25, quebrando preferencialmente em fronteiras de artigo/título e
  parágrafos, para a citação fazer sentido sozinha.
- **Busca híbrida** (`index.py`): BM25 (termo exato do juridiquês)
  combinado ao cosseno TF-IDF (proximidade de vocabulário), com
  tokenização em português — acentos normalizados e stopwords
  removidas. Scores dos dois componentes vão na resposta.
- **Resposta** (`answer.py`): prompt que manda usar somente os
  trechos e citar cada afirmação; geração opcional via Ollama local.

### Ferramentas MCP e CLI

| MCP | CLI | O que faz |
|---|---|---|
| `indexar_documentos` | `odisseu-rag indexar <pasta>` | Indexa documentos (idempotente) |
| `buscar_trechos` | `odisseu-rag buscar "<consulta>"` | Trechos com citação e scores |
| `perguntar` | `odisseu-rag perguntar "<pergunta>"` | Resposta fundamentada ou extrativo |
| `listar_documentos` | `odisseu-rag documentos` | Documentos indexados |
| `estatisticas_indice` | `odisseu-rag estatisticas` | Totais do índice |
| `baixar_leis` | `odisseu-rag baixar-leis --leis cdc,cpc` | Baixa leis de fonte pública (FONTES.md) |
| `indexar_documentos` (com `classificacao`) | `odisseu-rag indexar corpus-privado/` | Classifica e mascara dado pessoal na ingestão |
| `buscar_trechos`/`perguntar` (com `classificacao_max`) | `--classificacao-max publico` | Teto de classificação devolvido na busca |
| — | `odisseu-rag avaliar` | Recall@k e MRR nas perguntas douradas |

## Avaliação

12 perguntas douradas sobre o corpus de exemplo
(`eval/perguntas-douradas.json`), medindo se o documento esperado
aparece entre os trechos recuperados:

```bash
odisseu-rag avaliar
# {"perguntas": 12, "k": 3, "recall_at_k": 1.0, "mrr": 1.0, ...}
```

Resultado real da execução local: **recall@3 = 1,00 e MRR = 1,00**.
Há ainda 5 perguntas douradas sobre leis reais
(`eval/perguntas-leis.json`), para rodar depois de baixar CDC e CPC:

```bash
odisseu-rag baixar-leis --leis cdc,cpc
odisseu-rag avaliar --corpus corpus-leis --perguntas eval/perguntas-leis.json
# recall@3 = 1.0, MRR = 1.0 (2.471 trechos indexados, execução local)
```
Há ainda 10 perguntas sobre o corpus operacional
(`eval/perguntas-operacionais.json`): habilitação, exclusividade de
intimações, herdeiros, certidão, mandado parado, registro e
escalonamento de diligência e os dois modelos fictícios.

```bash
odisseu-rag avaliar --corpus corpus-operacional \
  --perguntas eval/perguntas-operacionais.json
# recall@3 = 1.0, MRR = 0.9 (execução local)
```

Com honestidade: o corpus de exemplo é pequeno (3 documentos), então
o número prova o pipeline, não desempenho em corpus grande. A graça é
o comando existir e rodar igual no seu corpus.

## Decisões técnicas

- **BM25 + TF-IDF local em vez de embeddings neurais por padrão.**
  Termo jurídico exato (“conclusão”, “repetição do indébito”) é onde
  BM25 brilha; TF-IDF cobre variação de vocabulário. Tudo em stdlib,
  offline, determinístico e explicável — ideal para CI e para quem
  não pode mandar documento para fora. A interface `Embedder` deixa a
  porta aberta para o extra `[neural]` (sentence-transformers
  multilíngue) quando o corpus crescer e sinônimo importar mais que
  termo exato.
- **SQLite em vez de banco vetorial.** Um arquivo, zero serviço,
  idempotência por hash e consulta simples. Para dezenas de milhares
  de trechos, a busca em memória sobre os tokens guardados continua
  rápida o bastante; acima disso, o roadmap prevê índice vetorial.
- **Sem fonte, sem resposta.** É a regra que separa RAG de chute:
  recuperação vazia devolve `sem_base`, e o prompt proíbe inventar
  artigo, prazo ou entendimento.

## Corpus de exemplo e fontes

- `corpus/glossario-movimentacoes.md` — texto original do projeto
  (MIT), a partir do uso comum das Tabelas Processuais Unificadas do
  CNJ.
- `corpus/direitos-consumidor-resumo.md` — resumo original de pontos
  do Código de Defesa do Consumidor (Lei nº 8.078/1990), texto legal
  de domínio público no Portal da Legislação do Planalto.
- `corpus/prazos-processuais-resumo.md` — resumo original de pontos do
  Código de Processo Civil (Lei nº 13.105/2015), idem.

Troque pela sua pasta de documentos públicos: `odisseu-rag indexar
minha-pasta/` — ou baixe leis completas com `baixar-leis`
(fontes e licenças em [FONTES.md](FONTES.md)). Para procedimento de
escritório, comece por `corpus-operacional/`; para material de
cliente, `corpus-privado/` com índice separado e as regras de
[SEGURANCA.md](SEGURANCA.md).

## Limitações e cuidados

- **Não é aconselhamento jurídico.** Confira sempre a fonte oficial
  (Planalto, tribunal, Diário de Justiça) e, para o caso concreto,
  um advogado.
- Busca lexical não entende sinônimo distante nem negação; corpus
  grande pede embeddings neurais e reranking (roadmap).
- PDF escaneado precisa de OCR antes da ingestão.
- Resumos do corpus são simplificações; a lei completa pode ter
  exceções que o resumo não cobre.

## Roadmap

- Embeddings neurais plugáveis (extra `[neural]`) e busca vetorial
- Reranker local sobre os candidatos da busca híbrida
- Corpus completo das Tabelas Processuais Unificadas (TPU/CNJ)
- Ingestão de HTML e DOCX; OCR opcional para PDF escaneado
- Publicação no PyPI

## Testes

```bash
pip install -e ".[dev,pdf]"
pytest -q
```

Testes offline, sem baixar modelo: chunking, tokenização, busca
híbrida, idempotência, citações, avaliação, catálogo/download de
leis (mockado), mascaramento de dados pessoais, classificação e
filtro de busca, índice somente-público, permissões/auditoria,
corpus operacional e smoke do servidor MCP.

## Licença

MIT. Veja [LICENSE](LICENSE).
