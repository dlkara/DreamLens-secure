"""
데모 설정: python manage.py <명령> --settings=dreamlens_project.demo_settings

MySQL, OpenAI 키, .env 없이 SQLite(demo.sqlite3)로 실행한다.
  python manage.py seed_demo --settings=dreamlens_project.demo_settings
  python manage.py runserver --settings=dreamlens_project.demo_settings
"""
import os

from django.core.management.utils import get_random_secret_key

# 비밀키는 자동 재시작 프로세스에도 같은 값이 전달되도록 환경변수에 둔다.
os.environ.setdefault('DREAMLENS_DEMO_KEY', get_random_secret_key())

# load_dotenv는 이미 있는 값을 덮어쓰지 않으므로, .env보다 먼저 값을 고정한다.
os.environ.update({
    'DJANGO_SECRET_KEY': os.environ['DREAMLENS_DEMO_KEY'],
    'DJANGO_DEBUG': 'True',
    'DJANGO_HTTPS': 'False',
    'DJANGO_ALLOWED_HOSTS': '',
    'DJANGO_CSRF_TRUSTED_ORIGINS': '',
    'TRUSTED_PROXY_COUNT': '0',
    'OPENAI_API_KEY': '',
    'GOOGLE_CLIENT_ID': '',
    'GOOGLE_CLIENT_SECRET': '',
    'KAKAO_CLIENT_ID': '',
    'NAVER_CLIENT_ID': '',
    'NAVER_CLIENT_SECRET': '',
})

from .settings import *  # noqa: E402,F401,F403

DEMO_MODE = True
AI_EMBEDDING_MODEL = 'demo-ngram'
# 데모 벡터는 낱말이 겹치는 만큼만 점수가 나와 실제 임베딩보다 기준을 낮춘다.
# 같은 소재의 짧은 문장은 0.27 안팎이다. 드물게 낱말만 겹친 다른 꿈도 0.3까지 나온다.
SIMILAR_DREAM_MIN_SCORE = 0.25

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'demo.sqlite3',
    }
}
