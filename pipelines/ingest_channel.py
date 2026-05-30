"""채널(광고) RAW 데이터 적재 파이프라인.

data/raw/channel/YYYY-MM-DD.csv 들을 읽어 하나의 정제된 테이블로 합친 뒤
data/processed/channel.parquet 로 저장한다.

매일 새 CSV가 raw/channel 에 떨어지면 이 스크립트를 다시 돌리기만 하면
전체가 갱신된다. (run_daily.py 가 호출)
"""
from __future__ import annotations

import glob
import os

import pandas as pd

# 경로 (이 파일 기준 프로젝트 루트)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(ROOT, "data", "raw", "channel")
OUT_PATH = os.path.join(ROOT, "data", "processed", "channel.parquet")

# RAW CSV 한글 헤더 -> 영문 스키마 매핑
COLUMNS = {
    "일": "date",
    "채널": "channel",
    "채널분류": "channel_type",
    "캠페인": "campaign",
    "캠페인목적": "objective",
    "그룹": "ad_group",
    "소재": "creative",
    "노출": "impressions",
    "클릭": "clicks",
    "비용": "cost",
    "회원가입": "signups",
    "구매": "purchases",
    "구매매출": "revenue",
}

NUMERIC_COLS = [
    "impressions", "clicks", "cost", "signups", "purchases", "revenue",
]


def load_raw() -> pd.DataFrame:
    files = sorted(glob.glob(os.path.join(RAW_DIR, "*.csv")))
    if not files:
        raise FileNotFoundError(f"채널 CSV가 없습니다: {RAW_DIR}")

    frames = []
    for f in files:
        try:
            # BOM 포함 UTF-8 -> utf-8-sig
            df = pd.read_csv(f, encoding="utf-8-sig")
        except pd.errors.EmptyDataError:
            print(f"[channel] 빈 파일 건너뜀: {os.path.basename(f)}")
            continue
        df = df.rename(columns={c.strip(): COLUMNS.get(c.strip(), c.strip())
                                for c in df.columns})
        frames.append(df)

    if not frames:
        raise ValueError("읽을 수 있는 채널 CSV가 없습니다.")
    return pd.concat(frames, ignore_index=True)


def transform(df: pd.DataFrame) -> pd.DataFrame:
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    for col in NUMERIC_COLS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    # 파생 지표
    df["ctr"] = (df["clicks"] / df["impressions"]).where(df["impressions"] > 0, 0)
    df["cpc"] = (df["cost"] / df["clicks"]).where(df["clicks"] > 0, 0)
    df["cpa"] = (df["cost"] / df["signups"]).where(df["signups"] > 0, 0)
    df["roas"] = (df["revenue"] / df["cost"]).where(df["cost"] > 0, 0)

    df = df.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
    return df


def run() -> str:
    df = transform(load_raw())
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    df.to_parquet(OUT_PATH, index=False)
    print(f"[channel] {len(df):,} rows -> {OUT_PATH} "
          f"({df['date'].min().date()} ~ {df['date'].max().date()})")
    return OUT_PATH


if __name__ == "__main__":
    run()
