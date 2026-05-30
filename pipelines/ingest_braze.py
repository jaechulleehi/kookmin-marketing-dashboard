"""Braze(CRM) RAW 데이터 적재 파이프라인.

data/raw/braze/campaigns/*.csv (라운드/월별) 를 통합.
※ 그레인이 '유저×메시지 발송 이벤트' 수준이라 채널/앱스플라이어(광고 집계)와는
   조인하지 않고 별도 분석 테이블로 둔다.

출력: data/processed/braze.parquet
"""
from __future__ import annotations

import glob
import os

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(ROOT, "data", "raw", "braze", "campaigns")
OUT_PATH = os.path.join(ROOT, "data", "processed", "braze.parquet")

DATE_COL = "sent_at"
NUMERIC_COLS = ["delivered", "opened", "clicked", "converted",
                "conversion_value", "unsubscribed"]


def load_raw() -> pd.DataFrame:
    files = sorted(glob.glob(os.path.join(RAW_DIR, "*.csv")))
    if not files:
        return pd.DataFrame()

    frames = []
    for f in files:
        try:
            df = pd.read_csv(f, encoding="utf-8-sig")
        except pd.errors.EmptyDataError:
            print(f"[braze] 빈 파일 건너뜀: {os.path.basename(f)}")
            continue
        df["_source_file"] = os.path.basename(f)
        frames.append(df)

    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def transform(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df.columns = [c.strip() for c in df.columns]
    if DATE_COL in df.columns:
        df["date"] = pd.to_datetime(df[DATE_COL], errors="coerce")
    for col in NUMERIC_COLS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    return df.sort_values("date").reset_index(drop=True) if "date" in df.columns else df


def run():
    df = transform(load_raw())
    if df.empty:
        print("[braze] RAW 파일 없음 - 건너뜀")
        return None
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    df.to_parquet(OUT_PATH, index=False)
    rng = f"{df['date'].min().date()} ~ {df['date'].max().date()}" if "date" in df else ""
    print(f"[braze] {len(df):,} rows -> {OUT_PATH} {rng}")
    return OUT_PATH


if __name__ == "__main__":
    run()
