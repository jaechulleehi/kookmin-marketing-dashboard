"""채널(광고 플랫폼) + 앱스플라이어(MMP) 조인 → 분석용 통합 테이블 생성.

조인 키: 일(date) / 채널(channel) / 캠페인(campaign) / 그룹(ad_group) / 소재(creative)

- 채널 데이터: 광고 '플랫폼이 리포트한' 지표 (노출/클릭/비용/회원가입/구매/구매매출)
- 앱스플라이어:  '앱에서 어트리뷰션된' 지표 (클릭/회원가입/구매/구매매출)
  → 같은 키에 대해 두 출처를 나란히 두어 비교/검증할 수 있게 한다.

출력: data/processed/marketing_joined.parquet
"""
from __future__ import annotations

import os

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROCESSED = os.path.join(ROOT, "data", "processed")
CHANNEL_PARQUET = os.path.join(PROCESSED, "channel.parquet")
APPSFLYER_PARQUET = os.path.join(PROCESSED, "appsflyer.parquet")
OUT_PATH = os.path.join(PROCESSED, "marketing_joined.parquet")

JOIN_KEYS = ["date", "channel", "campaign", "ad_group", "creative"]

# 채널 측 비교 지표(앱스플라이어에도 동일 이름 존재) → 접미사로 구분
CH_METRICS = {"clicks": "clicks_ch", "signups": "signups_ch",
              "purchases": "purchases_ch", "revenue": "revenue_ch"}
AF_METRICS = {"clicks": "clicks_af", "signups": "signups_af",
              "purchases": "purchases_af", "revenue": "revenue_af"}


def run() -> str:
    ch = pd.read_parquet(CHANNEL_PARQUET)
    af = pd.read_parquet(APPSFLYER_PARQUET)

    # 채널 전용(노출/비용/채널분류/캠페인목적)은 그대로 유지, 공통 지표만 접미사
    ch = ch.rename(columns=CH_METRICS)
    af = af.rename(columns=AF_METRICS)

    # 앱스플라이어에서 조인에 필요한 컬럼만 사용 (media_source는 참고용 유지)
    af_cols = JOIN_KEYS + ["media_source"] + list(AF_METRICS.values())
    af = af[[c for c in af_cols if c in af.columns]]

    # 키 중복 검사 (그레인 보장)
    for name, d in [("channel", ch), ("appsflyer", af)]:
        dup = d.duplicated(JOIN_KEYS).sum()
        if dup:
            print(f"[join] ⚠ {name} 에 조인키 중복 {dup}건 → 합산 집계")
            grp = d.groupby(JOIN_KEYS, as_index=False).sum(numeric_only=True)
            # 비집계 컬럼 복원
            non_num = [c for c in d.columns if c not in JOIN_KEYS
                       and c not in grp.columns]
            if non_num:
                first = d.groupby(JOIN_KEYS, as_index=False)[non_num].first()
                grp = grp.merge(first, on=JOIN_KEYS)
            if name == "channel":
                ch = grp
            else:
                af = grp

    j = ch.merge(af, on=JOIN_KEYS, how="left", indicator=True)

    matched = (j["_merge"] == "both").sum()
    only_ch = (j["_merge"] == "left_only").sum()
    print(f"[join] 매칭 {matched:,} / 채널만 {only_ch:,} / 전체 {len(j):,}")
    j = j.drop(columns="_merge")

    # 앱스플라이어 미매칭 행 0으로 채움
    for c in AF_METRICS.values():
        if c in j.columns:
            j[c] = j[c].fillna(0)

    # ── 파생 지표 ────────────────────────────────────────────
    # 플랫폼 효율 (비용/노출은 채널에만 존재)
    j["ctr"] = (j["clicks_ch"] / j["impressions"]).where(j["impressions"] > 0, 0)
    j["cpc"] = (j["cost"] / j["clicks_ch"]).where(j["clicks_ch"] > 0, 0)
    # CPA/ROAS는 '앱 어트리뷰션' 기준을 정답값으로 사용
    j["cpa"] = (j["cost"] / j["signups_af"]).where(j["signups_af"] > 0, 0)
    j["roas"] = (j["revenue_af"] / j["cost"]).where(j["cost"] > 0, 0)
    # 어트리뷰션 갭 (앱/플랫폼) — 1 미만이면 플랫폼이 과대 보고
    j["signup_gap"] = (j["signups_af"] / j["signups_ch"]).where(j["signups_ch"] > 0, 0)
    j["revenue_gap"] = (j["revenue_af"] / j["revenue_ch"]).where(j["revenue_ch"] > 0, 0)

    j = j.sort_values(JOIN_KEYS).reset_index(drop=True)
    os.makedirs(PROCESSED, exist_ok=True)
    j.to_parquet(OUT_PATH, index=False)
    print(f"[join] {len(j):,} rows -> {OUT_PATH}")
    return OUT_PATH


if __name__ == "__main__":
    run()
