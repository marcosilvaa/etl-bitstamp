import argparse
import pandas as pd
import time
from pathlib import Path
from src.fetch_data import MarketData

PAIR       = "btcusd"
INTERVAL   = "1m"
LIMIT      = 1000
START      = "2011-09-01"
PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / 'data'
FILE_NAME = f"{PAIR}_{INTERVAL}.parquet"
OUTPUT     = DATA_DIR / FILE_NAME
SLEEP      = 1.0
CHECKPOINT = 10  # save every N blocks

md = MarketData()


def build_output_path(pair: str, interval: str) -> Path:
    return DATA_DIR / f"{pair}_{interval}.parquet"


def consolidate_frames(frames: list[pd.DataFrame]) -> pd.DataFrame:
    df = pd.concat(frames)
    df = df[~df.index.duplicated(keep='first')]
    df.sort_index(inplace=True)
    return df


def save_frames(frames: list[pd.DataFrame], output: Path) -> pd.DataFrame:
    df = consolidate_frames(frames)
    df.to_parquet(output, engine='pyarrow')
    return df


def valid_limit(value: str) -> int:
    limit = int(value)
    if not 1 <= limit <= 1000:
        raise argparse.ArgumentTypeError("limit must be between 1 and 1000")
    return limit


def positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("value must be greater than or equal to 1")
    return parsed


def non_negative_float(value: str) -> float:
    parsed = float(value)
    if parsed < 0:
        raise argparse.ArgumentTypeError("value must be greater than or equal to 0")
    return parsed


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Downloads Bitstamp OHLCV candles and saves them as parquet."
    )
    parser.add_argument("--pair", default=PAIR, help=f"Trading pair. Default: {PAIR}")
    parser.add_argument(
        "--interval",
        default=INTERVAL,
        choices=MarketData._STEP_TO_SECONDS.keys(),
        help=f"Candle interval. Default: {INTERVAL}",
    )
    parser.add_argument(
        "--limit",
        default=LIMIT,
        type=valid_limit,
        help=f"Candles per block, between 1 and 1000. Default: {LIMIT}",
    )
    parser.add_argument(
        "--start",
        default=START,
        help=f"Start date accepted by pandas.Timestamp. Default: {START}",
    )
    parser.add_argument(
        "--sleep",
        default=SLEEP,
        type=non_negative_float,
        help=f"Pause in seconds between calls. Default: {SLEEP}",
    )
    parser.add_argument(
        "--checkpoint",
        default=CHECKPOINT,
        type=positive_int,
        help=f"Save every N new blocks. Default: {CHECKPOINT}",
    )
    return parser.parse_args()


def collect_forward(
    pair: str,
    interval: str,
    limit: int,
    next_start: str,
    all_frames: list[pd.DataFrame],
    output: Path,
    sleep: float,
    checkpoint: int,
    step: pd.Timedelta,
) -> list[pd.DataFrame]:
    new_blocks = 0

    while True:
        print(f"Fetching block from {next_start}")

        block = md.ohlc_data(
            pair=pair,
            interval=interval,
            limit=limit,
            start=next_start,
        )

        if block is None or block.empty:
            print("No data returned")
            break

        all_frames.append(block)
        new_blocks += 1
        n = len(block)
        print(f"    -> {n} candles | from {block.index[0]} to {block.index[-1]}")

        # Intermediate checkpoint
        if new_blocks % checkpoint == 0:
            print(f'    Saving checkpoint ({new_blocks} new blocks)')
            df_temp = save_frames(all_frames, output)
            print(f"    -> Checkpoint saved: {len(df_temp)} total candles")

        if n < limit:
            print("Last block (< LIMIT candles)")
            break

        last_ts = block.index[-1]
        next_start = (last_ts + step).strftime("%Y-%m-%d %H:%M:%S")

        time.sleep(sleep)

    return all_frames


def collect_backward(
    pair: str,
    interval: str,
    limit: int,
    start: str,
    output: Path,
    sleep: float,
    checkpoint: int,
    step: pd.Timedelta,
) -> list[pd.DataFrame]:
    start_ts = MarketData._to_unix_seconds(start)
    if start_ts is None:
        raise ValueError("Invalid `start` parameter")

    start_bound = pd.Timestamp(start_ts, unit="s", tz="UTC")
    end_ts = int(pd.Timestamp.now(tz="UTC").timestamp())
    step_seconds = int(step.total_seconds())
    all_frames: list[pd.DataFrame] = []
    new_blocks = 0

    while end_ts > start_ts:
        end_label = pd.to_datetime(end_ts, unit="s", utc=True)
        print(f"Fetching block ending at {end_label}")

        raw_block = md.ohlc_data(
            pair=pair,
            interval=interval,
            limit=limit,
            end=end_ts,
        )

        if raw_block is None or raw_block.empty:
            print("No data returned")
            break

        oldest_ts = int(raw_block.index[0].timestamp())
        block = raw_block[raw_block.index >= start_bound]

        if block.empty:
            print("Reached requested start boundary")
            break

        all_frames.append(block)
        new_blocks += 1
        n = len(block)
        print(f"    -> {n} candles | from {block.index[0]} to {block.index[-1]}")

        # Intermediate checkpoint
        if new_blocks % checkpoint == 0:
            print(f'    Saving checkpoint ({new_blocks} new blocks)')
            df_temp = save_frames(all_frames, output)
            print(f"    -> Checkpoint saved: {len(df_temp)} total candles")

        if oldest_ts <= start_ts:
            print("Reached requested start boundary")
            break

        next_end_ts = oldest_ts - step_seconds
        if next_end_ts >= end_ts:
            print("Stopping extraction because API pagination did not move backward")
            break

        end_ts = next_end_ts
        time.sleep(sleep)

    return all_frames


def load_data(
    pair=PAIR,
    interval=INTERVAL,
    limit=LIMIT,
    start=START,
    sleep=SLEEP,
    checkpoint=CHECKPOINT,
):
    pair = pair.lower()
    if interval not in MarketData._STEP_TO_SECONDS:
        raise ValueError(
            f"Invalid interval: {interval}. "
            f"Accepted values: {', '.join(MarketData._STEP_TO_SECONDS)}"
        )
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    if sleep < 0:
        raise ValueError("sleep must be greater than or equal to 0")
    if checkpoint < 1:
        raise ValueError("checkpoint must be greater than or equal to 1")

    output = build_output_path(pair, interval)
    output.parent.mkdir(parents=True, exist_ok=True)
    step = pd.Timedelta(seconds=MarketData._STEP_TO_SECONDS[interval])

    all_frames: list[pd.DataFrame]

    if output.exists():
        df_existing = pd.read_parquet(output)
        if df_existing.empty:
            print("Existing file is empty. Starting initial backfill")
            all_frames = collect_backward(
                pair=pair,
                interval=interval,
                limit=limit,
                start=start,
                output=output,
                sleep=sleep,
                checkpoint=checkpoint,
                step=step,
            )
        else:
            last_ts = df_existing.index.max()
            next_start = (last_ts + step).strftime("%Y-%m-%d %H:%M:%S")
            all_frames = [df_existing]
            print(f"Resuming from {next_start} ({len(df_existing)}) existing candles")
            all_frames = collect_forward(
                pair=pair,
                interval=interval,
                limit=limit,
                next_start=next_start,
                all_frames=all_frames,
                output=output,
                sleep=sleep,
                checkpoint=checkpoint,
                step=step,
            )
    else:
        print("Starting initial backfill")
        all_frames = collect_backward(
            pair=pair,
            interval=interval,
            limit=limit,
            start=start,
            output=output,
            sleep=sleep,
            checkpoint=checkpoint,
            step=step,
        )

    # Save final result
    if not all_frames:
        print("No candles collected")
        return pd.DataFrame()

    df = save_frames(all_frames, output)

    print(f"Total candles: {len(df)}")
    print(f'Period: {df.index[0]} -> {df.index[-1]}')

    print(f'Final file saved: {output}')
    return df
    
if __name__ == "__main__":
    args = parse_args()
    load_data(
        pair=args.pair,
        interval=args.interval,
        limit=args.limit,
        start=args.start,
        sleep=args.sleep,
        checkpoint=args.checkpoint,
    )
