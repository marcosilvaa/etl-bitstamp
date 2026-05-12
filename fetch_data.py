import os
import time
import requests
import pandas as pd
from datetime import datetime, timezone
from typing import Optional, Union

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None


class MarketData:
    """
    Minimal wrapper for Bitstamp public /api/v2/ohlc/{pair}/ endpoint.
    Implements two methods:
        - ohlc_data(...) returns up to 1000 candles (single block);
        - full_ohlc_data(...) walks the full history and returns
          a single DataFrame, matching the former Bybit class shape.
    """

    # ------------------------------------------------------------------
    # Interval -> seconds accepted by the API
    # ------------------------------------------------------------------
    _STEP_TO_SECONDS = {
        "1m": 60,
        "3m": 180,
        "5m": 300,
        "15m": 900,
        "30m": 1800,
        "1h": 3600,
        "2h": 7200,
        "4h": 14400,
        "6h": 21600,
        "12h": 43200,
        "1d": 86400,
        "3d": 259200,
    }
    _STEP_TO_TD = {k: pd.Timedelta(seconds=v) for k, v in _STEP_TO_SECONDS.items()}

    # ------------------------------------------------------------------
    # Constructor
    # ------------------------------------------------------------------
    def __init__(self):
        # Public API base URL, can be overridden via .env if needed.
        self.base_url = os.getenv(
            "BASE_URL_BITSTAMP", "https://www.bitstamp.net/api/v2/"
        )

    # ------------------------------------------------------------------
    # Helper - converts supported values to Unix seconds (UTC)
    # ------------------------------------------------------------------
    @staticmethod
    def _to_unix_seconds(ts: Optional[Union[int, str, datetime]]) -> Optional[int]:
        """int, ISO string or datetime -> seconds since epoch (UTC)."""
        if ts is None:
            return None
        if isinstance(ts, int):
            return ts
        if isinstance(ts, datetime):
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            else:
                ts = ts.astimezone(timezone.utc)
            return int(ts.timestamp())
        # string or another type pandas can parse
        try:
            pd_ts = pd.Timestamp(ts, tz="UTC")
            return int(pd_ts.timestamp())
        except Exception as exc:
            raise ValueError(f"Could not convert '{ts}' to timestamp") from exc

    # ------------------------------------------------------------------
    # One candle block (max 1000) - used internally
    # ------------------------------------------------------------------
    def ohlc_data(
        self,
        pair: str = "btcusd",
        interval: str = "1h",
        limit: int = 1000,
        start: Optional[Union[int, str, datetime]] = None,
        end: Optional[Union[int, str, datetime]] = None,
        exclude_current_candle: bool = False,
    ) -> pd.DataFrame:
        """
        Returns one OHLCV block.

        Parameters
        ----------
        pair                - symbol (ex.: 'btcusd')
        interval            - ``_STEP_TO_SECONDS`` key (ex.: '1h')
        limit               - 1-1000 (API maximum)
        start, end          - timestamps (Unix, ISO string or datetime). When
                              both are passed, ``end`` determines the upper
                              bound.
        exclude_current_candle - when True, the current in-progress candle is
                              not included.

        Returns
        -------
        pd.DataFrame with UTC index and open, high, low, close, volume columns.
        """
        if interval not in self._STEP_TO_SECONDS:
            raise ValueError(
                f"Invalid interval: {interval}. "
                f"Accepted values: {', '.join(self._STEP_TO_SECONDS)}"
            )
        if not (1 <= limit <= 1000):
            raise ValueError("limit must be between 1 and 1000")

        step_sec = self._STEP_TO_SECONDS[interval]

        params = {"step": step_sec, "limit": limit}
        if start is not None:
            params["start"] = self._to_unix_seconds(start)
        if end is not None:
            params["end"] = self._to_unix_seconds(end)
        if exclude_current_candle:
            params["exclude_current_candle"] = "true"

        url = f"{self.base_url}ohlc/{pair}/"
        r = requests.get(url, params=params, timeout=10)
        r.raise_for_status()
        payload = r.json()

        raw = payload.get("data", {}).get("ohlc", [])
        if not raw:
            return pd.DataFrame()            # empty block

        df = pd.DataFrame(
            raw,
            columns=["timestamp", "open", "high", "low", "close", "volume"],
        )
        # ---------- conversions ----------
        df["timestamp"] = pd.to_datetime(df["timestamp"].astype(int), unit="s", utc=True)
        df[["open", "high", "low", "close", "volume"]] = df[
            ["open", "high", "low", "close", "volume"]
        ].astype(float)

        df = df.set_index("timestamp").sort_index()
        return df

    # ------------------------------------------------------------------
    # Full collection - iterates backward
    # ------------------------------------------------------------------
    def full_ohlc_data(
        self,
        pair: str = "btcusd",
        interval: str = "1h",
        start: str = "2011-09-01",
        end: Optional[str] = None,
        limit: int = 1000,
        pause: float = 0.2,
        tz: str = "America/Sao_Paulo",
    ) -> pd.DataFrame:
        """
        Downloads all available history for the chosen pair/interval.

        Strategy (backward):
        1. `end_ts` = now (or `end` parameter);
        2. While `end_ts` > `start_ts`:
           * calls ``ohlc_data(end=end_ts)`` and gets up to ``limit`` candles
             immediately before ``end_ts``;
           * keeps only rows >= `start_ts`;
           * stores the block;
           * sets the next ``end_ts`` = (oldest block timestamp) - step;
        3. Concatenates, removes duplicates, converts timezone.

        Parameters
        ----------
        pair, interval, start, end, limit, pause, tz - same as Bybit.
        """
        # ----- initial validations -----
        if interval not in self._STEP_TO_SECONDS:
            raise ValueError(
                f"Invalid interval: {interval}. "
                f"Accepted values: {', '.join(self._STEP_TO_SECONDS)}"
            )
        if not (1 <= limit <= 1000):
            raise ValueError("limit must be between 1 and 1000")

        step_seconds = self._STEP_TO_SECONDS[interval]
        step_td = self._STEP_TO_TD[interval]

        start_ts = self._to_unix_seconds(start)
        if start_ts is None:
            raise ValueError("Invalid `start` parameter")

        end_ts = (
            self._to_unix_seconds(end)
            if end is not None
            else int(datetime.now(timezone.utc).timestamp())
        )

        blocks: list[pd.DataFrame] = []
        pbar = (
            tqdm(desc="Collecting Bitstamp candles", unit="block", leave=False)
            if tqdm
            else None
        )

        while end_ts > start_ts:
            # Requests a block that ends exactly at `end_ts`
            df = self.ohlc_data(
                pair=pair,
                interval=interval,
                limit=limit,
                end=end_ts,
                exclude_current_candle=False,
            )

            if df.empty:
                # No more candles (can happen when reaching the start of the series)
                break

            # Keeps only candles inside the requested lower bound
            df = df[df.index >= pd.Timestamp(start_ts, unit="s", tz="UTC")]

            if not df.empty:
                blocks.append(df)

            # The oldest timestamp in this block becomes the new upper bound.
            oldest_ts = int(df.index[0].timestamp())
            # Subtract one step to avoid duplicating the oldest candle.
            end_ts = oldest_ts - step_seconds

            if pause:
                time.sleep(pause)

            if pbar is not None:
                pbar.update(1)
                pbar.set_postfix({"last": pd.to_datetime(oldest_ts, unit="s")})

        if pbar is not None:
            pbar.close()

        if not blocks:
            return pd.DataFrame()   # nothing found

        # ------------------------------------------------------------------
        # Concatenation, duplicate removal and final sorting
        # ------------------------------------------------------------------
        full = pd.concat(blocks)
        full = full[~full.index.duplicated(keep="first")]
        full = full.sort_index()

        # ------------------------------------------------------------------
        # Optional timezone conversion
        # ------------------------------------------------------------------
        if tz.upper() != "UTC":
            full = full.tz_convert(tz)

        return full
