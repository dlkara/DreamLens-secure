# DreamLens

> AI 기반 꿈 해몽·기록·분석 웹 애플리케이션

> [!NOTE]
> 팀 프로젝트 [DreamLens](https://github.com/dlkara/DreamLens)를 개인적으로 보안 개선한 버전입니다. 원본 기능은 팀이 함께 만들었고, 개선 작업에는 Claude Code를 사용했습니다.

## 보안 개선 내역

| 단계 | 주요 변경 | PR |
| --- | --- | --- |
| 1단계 | 일기 작성·삭제 권한 확인, 비밀키 분리, AI 호출 제한 | [#1](https://github.com/dlkara/DreamLens-secure/pull/1) |
| 2단계 | 스크립트 삽입(XSS) 차단, 회원 정보 검증, 로그인 시도 제한 | [#2](https://github.com/dlkara/DreamLens-secure/pull/2) |
| 3단계 | 마이그레이션 복구, 취약 패키지 업데이트, HTTPS 설정 | [#3](https://github.com/dlkara/DreamLens-secure/pull/3) |
| 4단계 | 서버 오류(500) 수정, AI 응답 형식과 오류 처리 개선, 종료 예정 AI 모델 교체 | [#5](https://github.com/dlkara/DreamLens-secure/pull/5) |
| 5단계 | 회원 탈퇴와 개인정보 안내 추가, 코드·폴더 구조 정리, PR 자동 검사 | [#6](https://github.com/dlkara/DreamLens-secure/pull/6) |

사용자가 입력한 꿈을 LLM으로 해석하고, 꿈 일기와 월별 리포트를 통해 감정·꿈 유형·키워드를 기록하고 분석할 수 있는 Django 기반 웹 서비스입니다.

## 주요 기능

| 기능 | 설명 |
| --- | --- |
| AI 꿈 해몽 | 입력한 꿈 텍스트를 분석해 해몽, 키워드, 요약 결과 제공 |
| 유사 꿈 검색 | OpenAI Embedding과 FAISS를 활용한 의미 기반 유사 사례 검색 |
| 꿈 조합기 | 1~3개의 키워드를 조합해 새로운 꿈 해몽 생성 |
| 꿈 일기 | 로그인 사용자의 해몽 결과와 감정·꿈 유형 기록 |
| 월별 리포트 | 감정·꿈 유형 통계와 키워드 워드클라우드 제공 |
| 꿈 사전 | 분류별 꿈 키워드와 해몽 데이터 탐색 |

## Tech Stack

| Category | Stack |
| --- | --- |
| Backend | `Python` `Django 5.2` |
| Database | `MySQL` `Django ORM` |
| AI | `OpenAI API` `Embedding` `FAISS` |
| Frontend | `Django Template` `HTML` `CSS` `JavaScript` |
| Auth | `social-auth-app-django` |
| Deploy | `WhiteNoise` |
| Collaboration | `Git` `GitHub` `Notion` |

## My Role

- 스토리보드 작성 및 서비스 흐름 정리
- 꿈 조합기 LLM 로직 및 페이지 구현
- 월별 분석 리포트 구현
- 공통 헤더 구현
- 배포 및 일정 관리
- Git · Notion · 프로젝트 문서 관리

## Service Flow

```text
사용자 입력
   │
   ▼
Django Web Application
   ├─ 로그인 / 회원가입
   ├─ 꿈 해몽
   │    ├─ OpenAI API
   │    └─ Embedding + FAISS
   ├─ 꿈 조합기
   ├─ 꿈 일기
   ├─ 꿈 사전
   └─ 월별 리포트
          │
          ▼
        MySQL
```

## Implementation Details

### AI 꿈 해몽
- OpenAI API를 이용해 입력한 꿈 텍스트에 대한 해몽 결과를 생성합니다.
- 해몽, 키워드, 요약 등 서비스에서 사용하는 항목으로 응답을 나누어 처리합니다.
- 한국어 서비스에 맞게 프롬프트와 응답 형식을 조정했습니다.

### 유사 꿈 검색
- 꿈 텍스트를 Embedding 벡터로 변환합니다.
- FAISS를 이용해 의미적으로 가까운 꿈 데이터를 검색합니다.
- 검색 결과를 해몽 생성 과정에서 참고할 수 있도록 구성했습니다.

### 꿈 일기 및 리포트
- 로그인 사용자의 해몽 결과를 꿈 일기로 저장합니다.
- 감정·꿈 유형별 월간 통계를 제공하고 키워드를 워드클라우드로 시각화합니다.
- 월 단위로 일기와 리포트를 탐색할 수 있도록 화면 흐름을 구성했습니다.

## Security Considerations

- API Key와 DB 접속 정보는 `.env`로 분리해 저장소에 포함하지 않습니다.
- 로그인 사용자만 개인 기록 기능에 접근할 수 있도록 처리했습니다.
- 회원 탈퇴를 하면 계정과 해몽, 일기, 소셜 로그인 연결 정보를 함께 삭제합니다.
- 입력한 꿈이 OpenAI로 전송된다는 사실을 입력 화면과 개인정보 안내에 표시합니다.
- 배포 환경에서는 `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` 등 Django 설정을 별도로 관리합니다.

## Troubleshooting

| Issue | Cause | Resolution |
| --- | --- | --- |
| `NoReverseMatch` | URL name과 템플릿 참조 이름 불일치 | `urls.py`와 `{% url %}` 이름 통일 |
| 정적 파일 미반영 | `DEBUG=False` 환경에서 정적 파일 수집·서빙 설정 누락 | `STATIC_ROOT` 지정 후 `collectstatic` 적용 |
| FAISS 인덱스 로드 실패 | 인덱스 또는 메타데이터 파일 경로 불일치 | 실제 파일 위치와 경로 설정을 일치시키고 인덱스 재생성 |
| timezone 경고 | timezone 지원 상태에서 naive datetime 사용 | timezone-aware datetime을 사용하도록 수정 |

## Project Structure

```text
DreamLens-secure/
├─ manage.py
├─ dreamlens_project/        # 설정, 최상위 URL
├─ dreamlens_core/
│  ├─ views/                 # 해몽·일기·리포트·계정 화면 처리
│  ├─ ai.py                  # OpenAI 호출
│  ├─ dream_data.py          # 꿈 사전 데이터와 FAISS 검색
│  ├─ rate_limits.py         # AI 호출·로그인·가입 시도 제한
│  ├─ management/commands/   # build_dream_index
│  ├─ templates/, static/
│  └─ tests/
├─ experiments/              # Streamlit 시제품, 크롤링 노트북
├─ docs/erd/
├─ data/, vectorDB/          # 꿈 데이터와 검색 색인 (저장소에 포함하지 않음)
└─ .github/workflows/        # 테스트, 패키지 취약점 검사
```

## Run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # 값을 채운 뒤 진행

python manage.py migrate   # 테이블과 기본 꿈 종류·감정 데이터를 만듭니다
python manage.py runserver
```

해몽과 꿈 사전에는 꿈 데이터가 필요합니다. `data/dream.json`을 준비한 뒤 아래 명령을 실행하면 `data/meta_dream.json`과 `vectorDB/dream.index`가 만들어집니다. OpenAI 임베딩 비용이 발생하며, 실행 후에는 서버를 다시 시작해야 합니다.

```bash
python manage.py build_dream_index
```

MySQL 데이터베이스는 이모지를 구분해 저장할 수 있도록 다음과 같이 만듭니다.

```sql
CREATE DATABASE dreamlens_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
```

배포할 때는 `python manage.py collectstatic`을 먼저 실행해야 하며, `DJANGO_DEBUG`를 켜지 않으면 HTTPS로만 접속할 수 있습니다.

만료된 세션에는 비회원이 입력한 꿈이 남아 있을 수 있고 자동으로 지워지지 않으므로, 배포 환경에서는 `python manage.py clearsessions`를 하루에 한 번 실행하도록 예약합니다.

환경변수는 `.env.example`을 `.env`로 복사해 설정합니다. `DJANGO_SECRET_KEY`가 없으면 서버가 시작되지 않으며, 로컬 개발에서는 `DJANGO_DEBUG=True`를 지정합니다.

```env
DJANGO_SECRET_KEY=
DJANGO_DEBUG=
DJANGO_ALLOWED_HOSTS=
DJANGO_HTTPS=
TRUSTED_PROXY_COUNT=0
DB_NAME=
DB_USER=
DB_PASSWORD=
DB_HOST=
DB_PORT=
OPENAI_API_KEY=
```

테스트 실행 (MySQL과 OpenAI 키 없이 실행됩니다):

```bash
python manage.py test --settings=dreamlens_project.test_settings
```

## Team

| Member | Main Contribution |
| --- | --- |
| **이현정** | 팀장, 서비스 흐름·스토리보드, 꿈 조합기, 분석 리포트, 공통 헤더, 배포·협업 관리 |
| 김지우 | 꿈 사전 데이터, AI 처리 흐름, 해몽 기능, 꿈 일기 |
| 안주경 | ERD·화면 흐름, 로그인·회원가입, 접근 제어, CSS |
