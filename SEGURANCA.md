# Segurança no odisseu-rag — uso em escritório

Este documento separa o que o código **faz** do que continua sendo
responsabilidade de quem implanta. RAG com documento de cliente é
tratamento de dado pessoal e, muitas vezes, de informação sob sigilo
profissional: a ferramenta ajuda, mas não transfere a responsabilidade.

## O que já está implementado

- **Mascaramento na ingestão** de CPF, CNPJ, e-mail, telefone e RG
  rotulado, antes de hash e chunking — o dado não entra no índice,
  não aparece em busca/prompt e não vai no backup do banco. Ligado
  por padrão para documento `interno`/`sigiloso`, desligado para
  `publico` (lei pública não se mutila); `--mascarar` /
  `--sem-mascarar` forçam. O relatório de indexação conta quantos
  itens foram mascarados, por tipo e por documento. CPF/CNPJ só são
  mascarados com dígito verificador válido, para não apagar número
  de artigo, de lei ou de processo. `--mascarar-saida` repete o
  mascaramento no texto devolvido, como segunda barreira.
- **Classificação** `publico` < `interno` < `sigiloso` por documento,
  inferida da pasta (`corpus/`, `corpus-leis/` e
  `corpus-operacional/` = público; `corpus-privado/` = sigiloso;
  pasta desconhecida = interno) ou forçada com `--classificacao`.
  A busca aceita teto (`--classificacao-max publico` esconde o resto)
  e o índice pode nascer travado como somente-público
  (`--somente-publico` / `ODISSEU_RAG_SOMENTE_PUBLICO=1`), recusando
  documento interno/sigiloso — a barreira contra indexar a pasta do
  cliente no banco das leis. Para agente compartilhado, trave também
  a leitura com `ODISSEU_RAG_CLASSIFICACAO_MAX=publico`.
- **Permissões restritas**: o arquivo do índice (e o de auditoria)
  nasce `chmod 600` onde o sistema operacional suporta.
- **Auditoria local opcional** (`--auditoria auditoria.jsonl` ou
  `ODISSEU_RAG_AUDITORIA`): registra quem, quando, evento
  (indexação/busca), classificação, contagens e o **hash** da
  consulta — nunca o texto da pergunta nem do documento.
- **Pastas fora do git**: `corpus-privado/`, `corpus-leis/`, bancos
  `*.db` e `auditoria*.jsonl` estão no `.gitignore`.

Limites honestos do implementado: mascaramento por regex não pega
nome de pessoa, endereço, número de processo CNJ (identificador que
vincula ao caso) nem dado pessoal escrito por extenso; o vocabulário
do índice mistura termos de todas as classificações (mais um motivo
para índice separado); e permissão 600 não protege contra quem já
tem acesso à conta do sistema operacional ou ao disco sem criptografia.

## Sigilo profissional e LGPD (responsabilidade do escritório)

- O sigilo profissional do advogado (Estatuto da OAB, Lei nº
  8.906/1994, art. 34, VII) alcança o que o escritório coloca em
  qualquer sistema: indexar documento de cliente numa ferramenta é
  decisão do advogado responsável, não do software.
- Na LGPD (Lei nº 13.709/2018), defina a **base legal** do tratamento
  (em geral, execução de contrato com o cliente e/ou exercício
  regular de direitos em processo), aplique **minimização** (indexe
  só o necessário; prefira resumo/checklist a autos completos),
  **retenção com prazo** e **descarte** ao fim do caso, e saiba
  atender direitos do titular (acesso, correção, eliminação quando
  cabível). Dado sensível e processo em segredo de justiça pedem
  avaliação específica antes de qualquer indexação.
- **Nunca envie documento de cliente para LLM em nuvem** sem
  avaliação prévia de contrato, retenção e treinamento do provedor.
  O padrão seguro aqui é o modo extrativo (sem LLM) ou geração
  **local** via Ollama, na máquina do escritório. O prompt montado
  contém os trechos recuperados: tratar o prompt como documento.

## O que NÃO colocar no RAG

Senhas, tokens, chaves de API, certificados digitais e suas senhas;
documento sob segredo de justiça sem autorização expressa e base
legal; dado de cliente em corpus público ou em repositório git
(mesmo "temporário"); e o acervo inteiro "porque pode ser útil" —
minimização também é segurança.

## Implantação em escritório — checklist

1. Índices separados: um somente-público para leis/guias
   (`--somente-publico`) e um privado por área/cliente quando
   necessário, cada um com seu `--db`.
2. `corpus-privado/` fora de pasta sincronizada sem criptografia;
   disco com criptografia (BitLocker/FileVault/LUKS) e backup
   **criptografado**, com restauração testada.
3. Uma conta do sistema operacional por pessoa; acesso ao índice
   privado só para quem trabalha no caso.
4. Auditoria ligada no índice privado e revisão periódica do log.
5. Mascaramento ligado (padrão no privado) e conferência do
   relatório de itens mascarados a cada indexação.
6. Geração só local (Ollama) ou extrativa; nada de colar trecho
   sigiloso em chat de terceiro.
7. Retenção definida: ao encerrar o caso, apagar documentos-fonte,
   índice e backups conforme a política do escritório e a LGPD.
8. Treinamento rápido da equipe: classificação, o que não indexar
   e como registrar diligência/habilitação no corpus operacional.

## Resposta a incidente (resumo)

Suspeitou de vazamento (índice copiado, pasta sincronizada, acesso
indevido): contenha (revogue acesso, tire do ar), preserve evidências
e o log de auditoria, identifique quais documentos/classificações
foram expostos, envolva o advogado responsável e o encarregado de
dados (DPO) do escritório, e avalie comunicação à ANPD e aos
titulares nos prazos da LGPD. Depois, corrija a causa — em geral,
índice misturado ou pasta errada — antes de voltar a indexar.
