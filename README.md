<img src="./docs/banner.png" width="100%" alt="DreamLens 배너: 꿈을 해석하고 기록하는 웹 서비스" />

# DreamLens

> AI 기반 꿈 해몽·기록·분석 웹 애플리케이션

![CI](https://github.com/dlkara/DreamLens-v2/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.2-092E20?logo=django&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-8.0-4479A1?logo=mysql&logoColor=white)
![OpenAI](https://img.shields.io/badge/OpenAI-API-412991)
![FAISS](https://img.shields.io/badge/FAISS-vector%20search-0467DF)

## 프로젝트 소개

DreamLens는 꿈 해몽과 꿈 일기를 한곳에서 쓸 수 있는 웹 서비스입니다.

간밤에 꾼 꿈을 문장으로 입력하면, 모아 둔 해몽 데이터에서 의미가 비슷한 꿈 5개를 찾아 LLM이 참고할 자료로 넘깁니다. 사용자는 꿈의 분류와 해몽, 핵심 키워드, 요약을 받아 봅니다. 문장으로 쓰기 어려우면 "용, 바다, 열쇠"처럼 키워드만 넣는 꿈 조합기를 쓰거나, 꿈 사전에서 분류별로 찾아볼 수 있습니다. 여기까지는 로그인 없이 사용할 수 있습니다.

로그인하면 해몽 결과에 그날의 감정과 꿈 종류(길몽·일반몽·흉몽)를 골라 일기로 저장합니다. 일기는 달력에 색으로 표시되고, 월별 리포트에서 그달에 많이 느낀 감정과 자주 나온 키워드를 확인할 수 있습니다.

### 보안을 개선한 이유

[DreamLens](https://github.com/dlkara/DreamLens)는 3명이 함께 만든 팀 프로젝트입니다. 기능 구현을 마친 뒤 보안 관점에서 코드를 다시 점검했더니, 로그인하지 않은 사람도 다른 사용자의 일기를 지울 수 있었습니다. 꿈 일기에는 그날의 감정 같은 사적인 내용이 담기고, 해몽은 호출할 때마다 OpenAI 비용이 나갑니다. 실제로 공개하려면 먼저 고쳐야 할 문제라고 판단해 개인 저장소로 옮겨 단계별로 수정했습니다.

## 주요 기능

| AI 꿈 해몽 | 꿈 일기 |
| --- | --- |
| ![AI 해몽 결과 화면](docs/images/interpret.png) | ![월별 꿈 일기 달력](docs/images/diary.png) |
| 입력한 꿈의 해몽, 키워드, 요약 제공 | 길몽은 초록, 흉몽은 빨강으로 달력에 표시 |

| 월별 리포트 | 꿈 조합기 |
| --- | --- |
| ![감정별 분포 차트](docs/images/report.png) | ![키워드 조합 해몽 화면](docs/images/combine.png) |
| 감정·꿈 유형 통계와 키워드 워드클라우드 | 키워드 1~3개를 조합한 해몽 생성 |

| 참고한 꿈 보기 | 내 비슷한 꿈 찾기 | 데모 모드 |
| --- | --- | --- |
| ![입력과 비슷한 꿈 목록](docs/images/references.png) | ![내 일기 속 비슷한 꿈 목록](docs/images/similar.png) | ![데모 모드 안내와 예시 꿈 버튼](docs/images/demo.png) |
| 해몽할 때 LLM에 넘긴 비슷한 꿈 5개 표시 | 로그인하면 내 일기에서 비슷한 꿈을 최대 3개 표시 | MySQL과 OpenAI 키 없이 [로컬에서 실행](#데모로-실행) |

<sub>화면의 꿈과 해몽 문구는 예시입니다. 마지막 표의 화면은 데모 모드에서 캡처했습니다. 데모는 AI를 호출하지 않아 참고한 꿈의 제목이 다르고, 개수도 5개보다 적을 수 있습니다.</sub>

## 보안 개선

점검에서 찾은 문제와 수정 내용입니다. 테스트 127개를 작성했고, PR을 올리면 GitHub Actions에서 테스트와 패키지 취약점 검사가 실행됩니다.

| 발견한 문제 | 수정 내용 | PR |
| --- | --- | --- |
| 로그인 없이 다른 사람의 일기 삭제 가능 | 로그인과 작성자 확인 | [#1](https://github.com/dlkara/DreamLens-v2/pull/1) |
| AI 호출 횟수 제한 없음 | IP·계정·서비스 전체 한도 적용 | [#1](https://github.com/dlkara/DreamLens-v2/pull/1) |
| 꿈 내용에 넣은 스크립트가 일기·리포트 화면에서 실행됨 (XSS) | `json_script`와 `textContent`로 출력 | [#2](https://github.com/dlkara/DreamLens-v2/pull/2) |
| 로그인 시도 횟수 제한 없음 | 15분 동안 계정당 5회 실패하면 차단, 관리자 로그인에도 적용 | [#2](https://github.com/dlkara/DreamLens-v2/pull/2) |
| 마이그레이션 파일이 빠져 새 DB 생성 실패 | Git 기록에서 복구 | [#3](https://github.com/dlkara/DreamLens-v2/pull/3) |
| 형식이 틀린 AI 응답이 화면에 그대로 노출됨 | JSON 스키마로 응답을 받고, 형식이 틀리면 오류 안내만 표시 | [#5](https://github.com/dlkara/DreamLens-v2/pull/5) |
| 889줄짜리 `views.py`, 회원 탈퇴 기능 없음 | 기능별로 파일 분리, 회원 탈퇴 추가 | [#6](https://github.com/dlkara/DreamLens-v2/pull/6) |
| 아이디 중복 확인과 회원가입 횟수 제한 없음 | IP별 한도 적용 | [#7](https://github.com/dlkara/DreamLens-v2/pull/7) |

### 일기 삭제 권한

기존 코드는 요청에 담긴 일기 번호만 보고 삭제했습니다. 번호를 바꿔 보내면 다른 사람의 일기도 지워졌습니다.

```diff
+@login_required
 def diary_delete(request):
     ...
-    diary = Diary.objects.get(pk=pk)
+    diary = get_own(Diary, request, request.POST.get('pk'))
```

`get_own`은 로그인한 사용자의 일기만 조회합니다. 다른 사람의 일기 번호를 보내면 없는 번호를 보냈을 때와 같은 "삭제 실패" 안내가 나옵니다.

### AI 호출 제한

비회원은 해몽과 꿈 조합기를 합쳐 IP별로 1시간에 10회, 하루 20회까지 사용할 수 있습니다. OpenAI를 호출하기 직전에 횟수를 먼저 올리기 때문에 요청이 한꺼번에 들어와도 한도가 지켜집니다. 40개를 동시에 보냈을 때 10개만 통과했습니다.

`X-Forwarded-For` 헤더는 사용자가 조작할 수 있어 기본으로 무시합니다. 프록시를 쓸 때만 `TRUSTED_PROXY_COUNT`에 지정한 개수만큼 읽습니다.

### 남은 작업

- `gpt-6-luna`로 모델을 바꾼 뒤 실제 응답은 아직 확인하지 못했습니다. 소셜 로그인도 실제 계정으로는 테스트하지 않았습니다.
- 호출 횟수를 서버 프로세스마다 따로 세고 있어, 프로세스를 늘리려면 Redis 같은 공유 캐시가 필요합니다.
- 내 일기에서 비슷한 꿈을 고르는 최소 점수 0.4는 임시값입니다. 실제 임베딩으로는 아직 확인하지 못했습니다.

## Service Flow

```mermaid
flowchart LR
    A[꿈 입력] --> B[임베딩 변환]
    B --> C[(FAISS<br>비슷한 꿈 5개 검색)]
    C --> D[OpenAI<br>해몽 · 키워드 · 요약]
    D --> E[꿈 일기<br>MySQL]
    E --> F[월별 리포트]
```

입력한 꿈을 임베딩으로 바꿔 FAISS에서 비슷한 꿈 5개를 찾고, 그 해몽을 프롬프트에 넣습니다. 해몽 결과 화면에서도 LLM에 넘긴 비슷한 꿈 5개를 펼쳐 볼 수 있습니다. 로그인하면 내 일기에서 비슷한 꿈을 최대 3개 보여줍니다.

## Team & My Role

| Member | Main Contribution |
| --- | --- |
| **이현정 (PM)** | 스토리보드·서비스 흐름, 꿈 조합기(LLM 로직·페이지), 월별 분석 리포트, 공통 헤더, 배포·일정·문서 관리 |
| 김지우 | 꿈 사전 데이터, AI 처리 흐름, 해몽 기능, 꿈 일기 |
| 안주경 | ERD·화면 흐름, 로그인·회원가입, 접근 제어, CSS |

팀 프로젝트 이후의 보안 점검과 수정, 코드 구조 정리, 테스트·CI 추가는 이현정이 개인적으로 진행했습니다.

## Run

### 데모로 실행

MySQL과 OpenAI 키 없이 SQLite로 실행합니다. Python 3.12 가상환경에서 아래 명령을 차례로 실행하세요. 해몽은 미리 준비한 예시 데이터에서 비슷한 꿈을 찾아 보여주는 것이며, AI가 만든 답변이 아닙니다. 데모에서 입력한 내용은 외부로 보내지 않습니다.

```bash
pip install -r requirements-base.txt
python manage.py seed_demo --settings=dreamlens_project.demo_settings
python manage.py runserver --settings=dreamlens_project.demo_settings
```

Windows PowerShell에서는 가상환경 활성화 스크립트가 기본 설정에서 막힐 수 있습니다. 아래 명령은 활성화하지 않고 실행합니다.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-base.txt
.venv\Scripts\python manage.py seed_demo --settings=dreamlens_project.demo_settings
.venv\Scripts\python manage.py runserver --settings=dreamlens_project.demo_settings
```

`seed_demo`는 데모 계정과 예시 일기를 만듭니다. 계정은 `demo` / `dream-demo-1234`이며, 로그인 화면에도 표시됩니다.

### 전체 기능 실행

MySQL 8.0에 빈 데이터베이스를 먼저 만듭니다.

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # 비밀키, DB, OpenAI 키 입력. 로컬에서는 DJANGO_DEBUG=True
python manage.py migrate
python manage.py runserver
```

해몽과 꿈 사전을 쓰려면 꿈 데이터가 필요합니다. 데이터 준비와 소셜 로그인, 배포 방법은 [docs/setup.md](docs/setup.md)에 정리했습니다.

테스트는 MySQL과 OpenAI 키 없이 실행됩니다.

```bash
python manage.py test --settings=dreamlens_project.test_settings
```

<details>
<summary>폴더 구조</summary>

```text
DreamLens-v2/
├─ manage.py
├─ dreamlens_project/        # 설정, 최상위 URL
├─ dreamlens_core/
│  ├─ views/                 # 해몽·일기·리포트·계정 화면 처리
│  ├─ ai.py                  # OpenAI 호출
│  ├─ dream_data.py          # 꿈 사전 데이터와 FAISS 검색
│  ├─ demo/                  # 데모 모드: 예시 데이터와 글자 조각 검색
│  ├─ months.py              # 일기·리포트의 월 계산
│  ├─ rate_limits.py         # AI 호출·로그인·가입 시도 제한
│  ├─ similar_dreams.py      # 내 일기 속 비슷한 꿈 찾기
│  ├─ management/commands/   # build_dream_index, seed_demo
│  ├─ templates/, static/
│  └─ tests/
├─ experiments/              # Streamlit 시제품, 크롤링 노트북
├─ docs/erd/
├─ data/, vectorDB/          # 꿈 데이터와 검색 색인 (저장소에 포함하지 않음)
└─ .github/workflows/        # 테스트, 패키지 취약점 검사
```

</details>
