# load_ticker.py

`load_ticker.py` é o ponto de uso operacional do repositório. Ele usa `MarketData`, definido em `fetch_data.py`, para gerar ou atualizar arquivos parquet com candles OHLCV da Bitstamp.

O mesmo arquivo atende dois usos:

- execução via terminal com argumentos de linha de comando;
- importação em notebooks ou outros scripts Python por meio da função `load_data(...)`.

## Responsabilidade

O script:

1. Define parâmetros padrão de coleta.
2. Monta o caminho do arquivo parquet.
3. Verifica se já existe parquet salvo.
4. Se não existe parquet, faz backfill de trás para frente a partir dos candles mais recentes.
5. Se existe parquet, retoma a coleta a partir do último timestamp existente.
6. Busca novos blocos na API.
7. Salva checkpoints periódicos.
8. Salva o parquet final.
9. Retorna o `DataFrame` atualizado.

## Constantes padrão

As constantes configuradas no início do arquivo são:

| Constante | Valor padrão | Função |
|---|---|---|
| `PAIR` | `btcusd` | Par padrão da Bitstamp |
| `INTERVAL` | `1m` | Intervalo padrão dos candles |
| `LIMIT` | `1000` | Máximo de candles por chamada |
| `START` | `2011-09-01` | Data inicial padrão |
| `SLEEP` | `1.0` | Pausa em segundos entre chamadas |
| `CHECKPOINT` | `10` | Frequência de salvamento intermediário |

Outras constantes, como diretório de dados e nome-base do arquivo, permanecem fixas no código.

## Caminhos

O diretório raiz do projeto é calculado por:

```python
PROJECT_ROOT = Path(__file__).resolve().parent
```

Os arquivos parquet são salvos em:

```text
data/{pair}_{interval}.parquet
```

Exemplos:

```text
data/btcusd_1m.parquet
data/btcusd_1d.parquet
data/ethusd_1h.parquet
```

O diretório `data/` é criado automaticamente se ainda não existir.

## Função `load_data`

Assinatura:

```python
load_data(
    pair="btcusd",
    interval="1m",
    limit=1000,
    start="2011-09-01",
    sleep=1.0,
    checkpoint=10,
)
```

### Parâmetros

- `pair`: par da Bitstamp, por exemplo `btcusd`.
- `interval`: intervalo dos candles.
- `limit`: quantidade máxima de candles por bloco, entre `1` e `1000`.
- `start`: data inicial usada quando ainda não existe parquet salvo.
- `sleep`: pausa entre chamadas à API.
- `checkpoint`: quantidade de blocos novos entre salvamentos intermediários.

### Retorno

A função retorna o `DataFrame` final já consolidado e também salva o resultado em parquet.

Exemplo:

```python
from load_ticker import load_data

df = load_data("btcusd", interval="1d")
df.tail()
```

## Fundamento da coleta

`load_ticker.py` trabalha com dois fluxos complementares:

- carga inicial por backfill de trás para frente;
- atualização incremental para frente.

Essa divisão é parte central do funcionamento do repositório.

## Carga inicial

Quando o arquivo parquet ainda não existe, o script não começa a coleta diretamente em `start`.

Em vez disso, ele começa pelos candles mais recentes e usa o parâmetro `end` da API para voltar no tempo em blocos de até 1000 candles. A coleta para quando chega em `start`, ou quando a API não retorna mais dados.

Esse fluxo permite informar uma data inicial anterior ao histórico disponível da moeda. Quando isso acontece, o parquet é gerado a partir do primeiro candle encontrado pela Bitstamp.

## Atualização incremental

Quando o arquivo parquet já existe, o script lê o arquivo e identifica:

```python
last_ts = df_existing.index.max()
```

Depois calcula o próximo ponto de coleta usando o tamanho real do intervalo:

```python
next_start = last_ts + step
```

Isso evita baixar novamente candles que já estão no parquet.

## Checkpoints

Durante a execução, o script salva o parquet a cada `checkpoint` blocos novos.

Exemplo: com `checkpoint=10`, o arquivo é salvo depois de 10, 20, 30 blocos novos, e assim por diante.

Isso reduz perda de progresso em coletas longas.

## Execução via terminal

Ajuda:

```bash
python3 load_ticker.py --help
```

Executar com valores padrão:

```bash
python3 load_ticker.py
```

Executar BTC/USD diário:

```bash
python3 load_ticker.py --pair btcusd --interval 1d
```

Executar com data inicial, pausa e checkpoint customizados:

```bash
python3 load_ticker.py \
  --pair btcusd \
  --interval 1h \
  --start 2020-01-01 \
  --limit 1000 \
  --sleep 0.5 \
  --checkpoint 5
```

## Uso em Jupyter Notebook

Importe a função:

```python
from load_ticker import load_data
```

Atualize ou gere o parquet:

```python
df = load_data("btcusd", interval="1d")
```

Leia o resultado:

```python
df.tail()
```

Também é possível customizar os demais parâmetros:

```python
df = load_data(
    pair="btcusd",
    interval="1h",
    start="2020-01-01",
    sleep=0.5,
    checkpoint=5,
)
```

## Atenção ao formato do par

Use formato Bitstamp:

```python
load_data("btcusd", interval="1d")
```

Evite formato Yahoo Finance:

```python
load_data("BTC-USD", interval="1d")
```

Esse formato não pertence à API da Bitstamp e pode gerar `404 Not Found`.

## Validações

`load_data(...)` valida:

- `interval` precisa estar na lista suportada por `MarketData`.
- `limit` precisa estar entre `1` e `1000`.
- `sleep` precisa ser maior ou igual a `0`.
- `checkpoint` precisa ser maior ou igual a `1`.

Essas validações existem tanto para uso via terminal quanto para uso por importação em notebook.
