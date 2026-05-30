# 마케팅 RAW 데이터 적재 & Streamlit 시각화

매일 RAW 데이터(채널 광고 / 앱스플라이어 / Braze)를 적재·정제하고,
**채널 × 앱스플라이어를 일·채널·캠페인·그룹·소재 기준으로 조인**해
Streamlit 대시보드로 자동 시각화하는 프로젝트.

## 폴더 구조

```
국민대/
├── data/
│   ├── raw/                       # 원본(가공 전) — 매일 여기에 CSV가 쌓임
│   │   ├── channel/               #   채널(광고 플랫폼) 일자별  YYYY-MM-DD.csv   (90개)
│   │   ├── appsflyer/             #   앱스플라이어(MMP) 일자별  YYYY-MM-DD.csv   (90개)
│   │   └── braze/campaigns/       #   Braze(CRM) 라운드별        roundN_YYYY-MM.csv (3개)
│   └── processed/                 # 정제·통합 결과(parquet) — 앱이 읽는 데이터
│       ├── channel.parquet
│       ├── appsflyer.parquet
│       ├── braze.parquet
│       └── marketing_joined.parquet   ★ 채널×앱스플라이어 조인 = 핵심 분석 테이블
├── pipelines/                     # 적재(ETL)
│   ├── ingest_channel.py          #   채널 RAW   -> channel.parquet
│   ├── ingest_appsflyer.py        #   앱스플라이어 RAW -> appsflyer.parquet (+채널 표기 통일)
│   ├── ingest_braze.py            #   Braze RAW  -> braze.parquet
│   ├── build_joined.py            #   채널 ⨝ 앱스플라이어 -> marketing_joined.parquet
│   └── run_daily.py               #   매일 1회 실행 엔트리포인트(위 4개 순차 실행)
├── app/streamlit_app.py           # 대시보드(추이·차원분석·소재상세)
├── .streamlit/config.toml         # 테마/서버 설정
├── requirements.txt
└── README.md
```

### 데이터 흐름
```
raw/channel/*.csv ─┐
                   ├─(정제)→ channel.parquet  ─┐
raw/appsflyer/*.csv┘                           ├─(5키 조인)→ marketing_joined.parquet → Streamlit
                    →(정제)→ appsflyer.parquet ┘
raw/braze/*.csv     →(정제)→ braze.parquet  (별도 분석, 그레인 달라 조인 X)
```

## 핵심: 채널 × 앱스플라이어 조인

**조인 키 (5개):** `일(date) · 채널(channel) · 캠페인(campaign) · 그룹(ad_group) · 소재(creative)`

두 소스의 채널 표기가 달라 적재 시 통일한다(`ingest_appsflyer.py`):

| 앱스플라이어 미디어소스 | → 채널 |
|---|---|
| googleadwords_int | 구글 |
| naver_search | 네이버 |
| Facebook Ads | 메타 |

조인 결과는 같은 소재 단위로 두 출처 지표를 나란히 둔다:

| 구분 | 컬럼 | 의미 |
|---|---|---|
| 공통 키 | date, channel, channel_type, campaign, objective, ad_group, creative | |
| 채널(플랫폼 리포트) | impressions, **clicks_ch, cost, signups_ch, purchases_ch, revenue_ch** | 광고 플랫폼이 보고한 값 |
| 앱스플라이어(어트리뷰션) | **clicks_af, signups_af, purchases_af, revenue_af** | 앱에서 측정된 값 |
| 파생 | ctr, cpc, cpa, roas, **signup_gap, revenue_gap** | cpa/roas는 앱 기준, gap=앱÷플랫폼 |

> `signup_gap`/`revenue_gap`이 1보다 작으면 플랫폼이 전환을 과대 보고한 것 →
> 어트리뷰션 신뢰도·채널 효율을 교차 검증할 수 있다. (현재 데이터 기준 약 0.80)

현재 조인 결과: **3,420행, 채널↔앱스플라이어 100% 매칭**(미매칭 0).

## 사용법 (로컬)

Python 3.11+ 가상환경 권장:

```bash
python -m venv .venv
.venv\Scripts\activate            # (mac/linux: source .venv/bin/activate)
pip install -r requirements.txt   # 1) 의존성
python pipelines/run_daily.py     # 2) RAW -> processed (조인 포함)
streamlit run app/streamlit_app.py  # 3) 대시보드
```

## 🌐 온라인 데모 (Streamlit Community Cloud)

이 레포는 그대로 [Streamlit Community Cloud](https://share.streamlit.io)에 배포됩니다.
조인된 `data/processed/marketing_joined.parquet`가 커밋돼 있어 클라우드에서 즉시 렌더링됩니다.

- **Main file path:** `app/streamlit_app.py`
- **Branch:** `main`

## 매일 자동화 (Windows 작업 스케줄러)

1. `작업 스케줄러` → `기본 작업 만들기` → 트리거: 매일
2. 동작: 프로그램 시작
   - 프로그램: `python`
   - 인수: `pipelines\run_daily.py`
   - 시작 위치: `C:\Users\user\국민대`

매일 새 `YYYY-MM-DD.csv`를 `raw/channel`·`raw/appsflyer`에 떨어뜨리기만 하면
`run_daily.py`가 전체를 다시 합쳐 조인 테이블까지 멱등하게 갱신한다.
대시보드는 `@st.cache_data(ttl=600)`로 10분마다 자동 반영.

## 대시보드 구성
- **KPI**: 비용·노출·클릭·가입(앱/플랫폼)·매출·ROAS
- **탭1 추이 & 비교**: 일자별 매출·가입을 앱 vs 플랫폼으로 비교, 채널별 어트리뷰션 갭
- **탭2 차원별 분석**: 채널/캠페인/그룹/소재/목적 단위 집계 + CTR·CPA·ROAS
- **탭3 소재 상세**: 조인 그레인(소재 단위) 원본 + CSV 다운로드

## 환경 메모
- **Streamlit 1.58 / pandas 3.0 / altair 6** (Python 3.12 venv 기준) 동작·렌더링 검증 완료.
- 다크 테마(financial-dashboard) + KPI 스파크라인 카드 + 4개 탭 구성.
- Braze는 '유저×메시지 발송' 그레인이라 광고 집계와 조인하지 않고 별도 테이블로 유지.
