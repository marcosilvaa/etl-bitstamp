# fetch_data.py

`fetch_data.py` concentra o acesso direto à API pública da Bitstamp para baixar candles OHLCV. Ele não salva arquivos em disco; sua responsabilidade é consultar a API, validar os parâmetros básicos e devolver os dados em `pandas.DataFrame`.

## Responsabilidade

O arquivo define a classe `MarketData`, que encapsula o endpoint:

```text
https://www.bitstamp.net/api/v2/ohlc/{pair}/
```

Essa classe oferece duas formas de coleta:

- `ohlc_data(...)`: busca um único bloco de candles, limitado a até 1000 registros.
- `full_ohlc_data(...)`: percorre o histórico em múltiplos blocos e retorna um único `DataFrame`.

## Dependências

O script usa:

- `requests` para chamadas HTTP.
- `pandas` para conversão e estruturação dos dados.
- `datetime` para timestamps UTC.
- `time` para pausas entre chamadas.
- `tqdm` opcionalmente para barra de progresso em coletas longas.

Se `tqdm` não estiver instalado, o código continua funcionando sem barra de progresso.

## Configuração de URL

Por padrão, a URL base é:

```text
https://www.bitstamp.net/api/v2/
```

Ela pode ser sobrescrita pela variável de ambiente:

```bash
BASE_URL_BITSTAMP=https://www.bitstamp.net/api/v2/
```

Isso é útil para testes, proxies ou ambientes em que a URL da API precise ser controlada externamente.

## Formato do par

A Bitstamp espera o par no formato usado pela própria exchange, sem hífen:

```text
btcusd
ethusd
```

Não use formato de Yahoo Finance, como:

```text
BTC-USD
```

Esse formato é convertido para `btc-usd` pelo `load_ticker.py` atual e causa erro `404 Not Found` na Bitstamp.

## Intervalos suportados

Os intervalos aceitos são definidos em `_STEP_TO_SECONDS`:

| Intervalo | Segundos |
|---|---:|
| `1m` | 60 |
| `3m` | 180 |
| `5m` | 300 |
| `15m` | 900 |
| `30m` | 1800 |
| `1h` | 3600 |
| `2h` | 7200 |
| `4h` | 14400 |
| `6h` | 21600 |
| `12h` | 43200 |
| `1d` | 86400 |
| `3d` | 259200 |

Qualquer intervalo fora dessa lista gera `ValueError`.

## Conversão de timestamp

O método interno `_to_unix_seconds(...)` aceita:

- `int`: tratado como timestamp Unix em segundos.
- `str`: convertido com `pandas.Timestamp(..., tz="UTC")`.
- `datetime`: convertido para UTC antes de virar Unix timestamp.
- `None`: preservado como `None`.

Esse método é usado para montar os parâmetros `start` e `end` da API da Bitstamp.

## Método `ohlc_data`

Assinatura:

```python
ohlc_data(
    pair: str = "btcusd",
    interval: str = "1h",
    limit: int = 1000,
    start: Optional[Union[int, str, datetime]] = None,
    end: Optional[Union[int, str, datetime]] = None,
    exclude_current_candle: bool = False,
) -> pd.DataFrame
```

### Parâmetros

- `pair`: par negociado no formato Bitstamp, por exemplo `btcusd`.
- `interval`: intervalo do candle, por exemplo `1m`, `1h` ou `1d`.
- `limit`: quantidade de candles no bloco. Deve estar entre `1` e `1000`.
- `start`: limite inferior da busca.
- `end`: limite superior da busca.
- `exclude_current_candle`: quando `True`, remove o candle ainda em formação.

### Retorno

Retorna um `DataFrame` com:

- índice: `timestamp` em UTC.
- colunas: `open`, `high`, `low`, `close`, `volume`.
- tipos: colunas numéricas convertidas para `float`.

Exemplo de uso:

```python
from fetch_data import MarketData

md = MarketData()
df = md.ohlc_data(pair="btcusd", interval="1d", start="2024-01-01")
df.head()
```

## Método `full_ohlc_data`

Assinatura:

```python
full_ohlc_data(
    pair: str = "btcusd",
    interval: str = "1h",
    start: str = "2011-09-01",
    end: Optional[str] = None,
    limit: int = 1000,
    pause: float = 0.2,
    tz: str = "America/Sao_Paulo",
) -> pd.DataFrame
```

### Estratégia

Esse método coleta o histórico de trás para frente:

1. Define `end_ts` como agora, ou como o valor de `end`.
2. Chama `ohlc_data(..., end=end_ts)` para buscar um bloco.
3. Guarda os candles dentro do intervalo solicitado.
4. Move `end_ts` para antes do candle mais antigo do bloco.
5. Repete até chegar em `start`.
6. Concatena os blocos, remove duplicidades e ordena o índice.

### Fuso horário

O retorno é convertido para o fuso informado em `tz`. O padrão é:

```text
America/Sao_Paulo
```

Se `tz="UTC"`, o índice permanece em UTC.

## Erros comuns

### `404 Client Error: Not Found`

Normalmente indica par inválido para a Bitstamp.

Errado:

```python
load_data("BTC-USD", interval="1d")
```

Certo:

```python
load_data("btcusd", interval="1d")
```

### `ValueError: Invalid interval`

Indica que o intervalo informado não está na lista suportada por `_STEP_TO_SECONDS`.

### `ValueError: limit must be between 1 and 1000`

Indica que o `limit` ultrapassou o máximo aceito pela API.

