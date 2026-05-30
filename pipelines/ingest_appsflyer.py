"""앱스플라이어(MMP) RAW 데이터 적재 파이프라인.

data/raw/appsflyer/YYYY-MM-DD.csv 들을 통합해 data/processed/appsflyer.parquet 생성.

핵심: 앱스플라이어의 '미디어소스'를 채널 데이터의 '채널'(구글/네이버/메타)로
매핑해 두어야 이후 채널 데이터와 조인된다.
"""
from __future__ import annotations

import glob
import os

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(ROOT, "data", "raw", "appsflyer")
OUT_PATH = os.path.join(ROOT, "data", "processed", "appsflyer.parquet")

# RAW(한글) -> 영문 스키마
COLUMNS = {
    "일": "date",
    "미디어소스": "media_source",
    "캠페인": "campaign",
    "그룹": "ad_group",
    "소재": "creative",
    "클릭": "clicks",
    "회원가입": "signups",
    "구매": "purchases",
    "구매매출": "revenue",
}

# 앱스플라이어 미디어소스 -> 채널 데이터의 '채널' 표기 통일
MEDIA_SOURCE_TO_CHANNEL = {
    "googleadwords_int": "구글",
    "naver_search": "네이버",
    "Facebook Ads": "메타",
}

NUMERIC_COLS = ["clicks", "signups", "purchases", "revenue"]


def load_raw() -> pd.DataFrame:
    files = sorted(glob.glob(os.path.join(RAW_DIR, "*.csv")))
    if not files:
        return pd.DataFrame()

    frames = []
    for f in files:
        try:
            df = pd.read_csv(f, encoding="utf-8-sig")
        except pd.errors.EmptyDataError:
            print(f"[appsflyer] 빈 파일 건너뜀: {os.path.basename(f)}")
            continue
        df = df.rename(columns={c.strip(): COLUMNS.get(c.strip(), c.strip())
                                for c in df.columns})
        frames.append(df)

    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def transform(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    for col in NUMERIC_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    # 채널 표기 통일 (조인 키)
    df["channel"] = df["media_source"].map(MEDIA_SOURCE_TO_CHANNEL)
    unmapped = df[df["channel"].isna()]["media_source"].unique()
    if len(unmapped):
        print(f"[appsflyer] ⚠ 매핑 안 된 미디어소스: {list(unmapped)} "
              f"-> MEDIA_SOURCE_TO_CHANNEL 에 추가 필요")

    return df.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)


def run():
    df = transform(load_raw())
    if df.empty:
        print("[appsflyer] RAW 파일 없음 - 건너뜀")
        return None
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    df.to_parquet(OUT_PATH, index=False)
    print(f"[appsflyer] {len(df):,} rows -> {OUT_PATH} "
          f"({df['date'].min().date()} ~ {df['date'].max().date()})")
    return OUT_PATH


if __name__ == "__main__":
    run()
