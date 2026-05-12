# ETL BTC

Repositório simples para coletar candles OHLCV da Bitstamp, salvar em arquivos parquet e manter esses arquivos atualizados de forma incremental.

O foco atual é permitir dois fluxos de uso:

- rodar pelo terminal com argumentos de linha de comando;
- importar uma função em Jupyter Notebook para atualizar os dados sempre que necessário.

## Estrutura

```text
.
├── fetch_data.py
├── load_ticker.py
├── data/
├── docs/
│   ├── fetch_data.md
│   └── load_ticker.md
├── pyproject.toml
└── requirements.txt
```

## Documentação

- [docs/fetch_data.md](docs/fetch_data.md): descreve o cliente da API da Bitstamp, a classe `MarketData`, os intervalos aceitos e os formatos de retorno.
- [docs/load_ticker.md](docs/load_ticker.md): descreve o script operacional, a função `load_data(...)`, o modo incremental, os checkpoints e o uso via terminal/notebook.

## Proposta do repositório

Este projeto baixa dados históricos de mercado da Bitstamp e os organiza localmente em parquet.

O arquivo parquet é atualizado de forma incremental: se já existir um arquivo para o par e intervalo escolhidos, o script identifica o último timestamp salvo e busca apenas os candles posteriores.

Isso permite manter uma base local leve para análises, estudos, notebooks e pipelines posteriores.

## Instalação

Com `requirements.txt`:

```bash
pip install -r requirements.txt
```

Com Poetry:

```bash
poetry install
```

## Formato correto do par

A Bitstamp espera pares sem hífen:

```text
btcusd
ethusd
```

Não use formato de Yahoo Finance:

```text
BTC-USD
```

Exemplo incorreto:

```python
load_data("BTC-USD", interval="1d")
```

Esse formato tende a gerar erro `404 Not Found`, porque a URL fica parecida com:

```text
https://www.bitstamp.net/api/v2/ohlc/btc-usd/
```

Use:

```python
load_data("btcusd", interval="1d")
```

## Uso via terminal

Ver ajuda:

```bash
python3 load_ticker.py --help
```

Rodar com valores padrão:

```bash
python3 load_ticker.py
```

Baixar ou atualizar BTC/USD diário:

```bash
python3 load_ticker.py --pair btcusd --interval 1d
```

Baixar ou atualizar BTC/USD horário a partir de 2020:

```bash
python3 load_ticker.py \
  --pair btcusd \
  --interval 1h \
  --start 2020-01-01 \
  --limit 1000 \
  --sleep 0.5 \
  --checkpoint 5
```

Argumentos disponíveis:

| Argumento | Padrão | Descrição |
|---|---|---|
| `--pair` | `btcusd` | Par no formato Bitstamp |
| `--interval` | `1m` | Intervalo dos candles |
| `--limit` | `1000` | Candles por chamada |
| `--start` | `2011-09-01` | Data inicial quando não há parquet prévio |
| `--sleep` | `1.0` | Pausa entre chamadas |
| `--checkpoint` | `10` | Salva a cada N blocos novos |

## Uso via Jupyter Notebook

Importe a função:

```python
from load_ticker import load_data
```

Atualize ou gere o parquet:

```python
df = load_data("btcusd", interval="1d")
```

Visualize os dados:

```python
df.tail()
```

Exemplo com parâmetros customizados:

```python
df = load_data(
    pair="btcusd",
    interval="1h",
    start="2020-01-01",
    limit=1000,
    sleep=0.5,
    checkpoint=5,
)
```

Sempre que essa função for executada, ela:

1. procura o parquet correspondente em `data/`;
2. lê os dados existentes, se houver;
3. identifica o último candle salvo;
4. busca candles novos na Bitstamp;
5. salva o parquet atualizado;
6. retorna o `DataFrame` consolidado.

## Saída

Os arquivos são salvos em:

```text
data/{pair}_{interval}.parquet
```

Exemplos:

```text
data/btcusd_1m.parquet
data/btcusd_1d.parquet
data/ethusd_1h.parquet
```

## Leitura direta do parquet

Depois de gerado, o parquet pode ser lido diretamente:

```python
import pandas as pd

df = pd.read_parquet("data/btcusd_1d.parquet")
df.tail()
```

## Erros comuns

### `404 Client Error: Not Found`

Provável par inválido para a Bitstamp. Use `btcusd`, não `BTC-USD`.

### `Invalid interval`

O intervalo informado não está na lista aceita:

```text
1m, 3m, 5m, 15m, 30m, 1h, 2h, 4h, 6h, 12h, 1d, 3d
```

### Dependência ausente

Instale dependências com:

```bash
pip install -r requirements.txt
```

