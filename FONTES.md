# Fontes de leis brasileiras para o corpus

O odisseu-rag não embute leis no repositório: ele **baixa** os textos
para a sua máquina (`corpus-leis/`, fora do git) a partir de fontes
públicas, respeitando a licença de cada uma.

```bash
odisseu-rag baixar-leis --listar                 # catálogo da fonte padrão
odisseu-rag baixar-leis --leis cdc,cpc,clt       # baixa só o que você quer
odisseu-rag indexar corpus-leis/
odisseu-rag perguntar "qual o prazo de arrependimento na compra online?"
```

## Fontes integradas

### 1. Lex Vade Mecum (padrão) — CC BY 4.0

- Repositório: https://github.com/oliveiracarlosadv/Lex-Vade-Mecum
- Conteúdo: 22 normas em Markdown fiéis ao Planalto, com análises,
  interpretação e palavras-chave por artigo — formato pensado para
  RAG. CDC, CPC, Código Civil, CF/88, CLT, Código Penal, CPP, CTB,
  CTN, LINDB, Estatuto da OAB, LEP e outras (`--listar` mostra tudo).
- Tamanho: ~10 MB o repositório; cada lei de ~60 KB a ~2 MB.
- Licença: textos de lei são domínio público (Lei nº 9.610/1998,
  art. 8º, IV); análises/organização/formatação em **CC BY 4.0** —
  uso inclusive comercial, com o crédito obrigatório
  “Lex Vade Mecum — Carlos Alexandre Albuquerque Oliveira
  (Lex Tecnologias)”, que o comando grava em `corpus-leis/ATRIBUICAO.md`.
- Uso recomendado: **fonte padrão** para corpus jurídico, inclusive
  em projeto comercial/freelance, mantendo a atribuição.

### 2. JurisForce Vade Mecum (opcional) — CC BY-NC 4.0 ⚠️

- Repositório: https://github.com/JurisForce/jurisforce-vade-mecum
  (também dataset `JurisForce/vade-mecum-br` no Hugging Face)
- Conteúdo: CF/88 + 44 normas, ~11 mil dispositivos estruturados por
  artigo, em Markdown e JSON. Inclui leis que o Lex não tem, como
  LGPD, ECA, Marco Civil, Lei Maria da Penha e nova Lei de Licitações.
- Tamanho: ~4,7 MB.
- Licença: compilação em **CC BY-NC 4.0 — uso não comercial**. Por
  isso nada dela é embutido aqui: `--fonte jurisforce` baixa só para
  a sua máquina, imprime o aviso e grava a restrição no
  `ATRIBUICAO.md`. Não redistribua comercialmente o material baixado.
- Uso recomendado: estudo e uso pessoal, ou para cobrir uma lei
  ausente na fonte padrão sabendo da restrição.

```bash
odisseu-rag baixar-leis --fonte jurisforce --leis lgpd,eca
```

## Fontes avaliadas e não integradas (por enquanto)

| Fonte | Conteúdo | Tamanho | Por que não integrar agora |
|---|---|---|---|
| [ctresb/leis](https://github.com/ctresb/leis) | ~324 mil normas federais e estaduais em Markdown | ~8,5 GB | Grande demais para download padrão; serve como fonte avançada via sparse checkout ou download avulso de arquivo. Scripts em MIT. |
| [lexifina/brazil-law](https://github.com/lexifina/brazil-law) | Legislação com histórico em git, um arquivo por artigo | ~21 GB | Excelente para estudar evolução de artigos no tempo; pesado demais para corpus local comum. Referência, não integração. |
| Datasets Kaggle/Hugging Face de legislação federal | Vários, em CSV/JSON | varia | Licenças variam (ODbL, CC BY etc.); conferir caso a caso antes de embutir ou redistribuir. O JurisForce acima já cobre o caso Hugging Face. |

## Cuidados

- **Confira o texto oficial vigente no Planalto**
  (https://www.planalto.gov.br) antes de usar qualquer trecho em
  peça, parecer ou decisão. Nenhuma fonte aqui garante vigência ou
  atualização na data da sua consulta — lei muda, e corpus baixado
  envelhece. Rebaixe com `--forcar` para atualizar.
- As análises/interpretações que acompanham os artigos na fonte Lex
  são conteúdo do autor da compilação (CC BY), não texto de lei.
  A citação do odisseu-rag aponta o arquivo; confira se o trecho é
  o dispositivo ou o comentário.
- Isto é ferramenta de estudo e produtividade, **não é
  aconselhamento jurídico**.
