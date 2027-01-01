# 실행과 배포

## 데모 실행

MySQL, OpenAI 키, `.env` 없이 SQLite(`demo.sqlite3`)로 실행합니다. 해몽은 예시 데이터에서 찾은 내용이며 AI가 만든 답변이 아닙니다.

```bash
pip install -r requirements-base.txt
python manage.py seed_demo --settings=dreamlens_project.demo_settings
python manage.py runserver --settings=dreamlens_project.demo_settings
```

계정은 `demo` / `dream-demo-1234`입니다. `seed_demo`를 다시 실행해도 일기는 더 생기지 않고 비밀번호만 위 값으로 맞춰집니다.

## 1. 데이터베이스

이모지를 구분해 저장할 수 있도록 MySQL 8.0에서 다음과 같이 만듭니다.

```sql
CREATE DATABASE dreamlens_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
```

## 2. 패키지와 환경변수

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

`.env`에 `DJANGO_SECRET_KEY`, `DB_*`, `OPENAI_API_KEY`를 채우고, 로컬 개발에서는 `DJANGO_DEBUG=True`를 지정합니다. 각 항목의 설명은 `.env.example`에 있습니다. 소셜 로그인을 쓰려면 `GOOGLE_*`, `KAKAO_*`, `NAVER_*`도 채우고, 각 개발자 콘솔에 아래 주소를 콜백 주소로 등록합니다.

```text
http://127.0.0.1:8000/oauth/complete/google-oauth2/
http://127.0.0.1:8000/oauth/complete/kakao/
http://127.0.0.1:8000/oauth/complete/naver/
```

## 3. 꿈 데이터

해몽과 꿈 사전에 필요합니다. `data/dream.json`을 준비한 뒤 실행하면 `data/meta_dream.json`과 `vectorDB/dream.index`가 만들어집니다. OpenAI 임베딩 비용이 발생하며, 서버가 켜져 있었다면 다시 시작해야 합니다.

```bash
python manage.py build_dream_index
```

## 4. 실행

```bash
python manage.py migrate   # 테이블과 기본 꿈 종류·감정 데이터를 만듭니다
python manage.py runserver
```

## 배포

- `DJANGO_DEBUG`를 비워 두고 `DJANGO_ALLOWED_HOSTS`에 도메인을 지정합니다. HTTPS로만 접속할 수 있습니다.
- nginx 같은 프록시를 앞에 두면 `TRUSTED_PROXY_COUNT`를 지정합니다. 지정하지 않으면 IP별 횟수 제한이 모든 접속자를 한 명으로 셉니다.
- 서버를 시작하기 전에 `python manage.py collectstatic`을 실행합니다.
- `python manage.py clearsessions`를 하루에 한 번 실행하도록 예약합니다. 만료된 세션에는 비회원이 입력한 꿈이 남아 있을 수 있고, 자동으로 지워지지 않습니다.

## 테스트

MySQL과 OpenAI 키 없이 실행됩니다.

```bash
python manage.py test --settings=dreamlens_project.test_settings
```

## 횟수 제한

| 대상 | 한도 |
| --- | --- |
| AI 해몽·조합 (비로그인, IP별) | 1시간 10회, 하루 20회 |
| AI 해몽·조합 (로그인, 계정별) | 1시간 20회, 하루 50회 |
| AI 해몽·조합 (서비스 전체) | 하루 500회 |
| 로그인 실패 | 15분 동안 IP별로 한 계정 5회, 전체 계정 30회 |
| 아이디 중복 확인 (IP별) | 10분 20회 |
| 회원가입 시도 (IP별) | 1시간 30회 |

한도는 `dreamlens_project/settings.py`에서 바꿀 수 있습니다. 횟수는 서버 프로세스마다 따로 세므로, 프로세스를 여러 개 띄울 때는 `CACHES`를 Redis 같은 공유 캐시로 바꿔야 합니다.
