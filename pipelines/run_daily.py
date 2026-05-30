"""매일 1회 실행하는 통합 적재 엔트리포인트.

RAW(채널/앱스플라이어/Braze) → processed/*.parquet → 조인 테이블 생성.
Windows 작업 스케줄러나 cron에 등록해 매일 자동 실행.

  python pipelines/run_daily.py
"""
from __future__ import annotations

import build_joined
import ingest_appsflyer
import ingest_braze
import ingest_channel


def main() -> None:
    print("=== daily ingest 시작 ===")
    # 1) 소스별 적재
    ingest_channel.run()
    ingest_appsflyer.run()
    ingest_braze.run()
    # 2) 채널 × 앱스플라이어 조인 (핵심 분석 테이블)
    build_joined.run()
    print("=== 완료 ===")


if __name__ == "__main__":
    main()
