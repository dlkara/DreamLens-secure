import json
import os
import re
import subprocess
import sys

from django.conf import settings
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from ..models import DreamType, Emotion


class PageTests(SimpleTestCase):
    def test_missing_static_file_returns_404(self):
        self.assertEqual(self.client.get('/static/none.css').status_code, 404)

    def test_external_files_are_pinned_with_integrity(self):
        for path in (settings.BASE_DIR / 'dreamlens_core' / 'templates').rglob('*.html'):
            for tag in re.findall(r'<(?:script|link)[^>]*https://[^>]*>', path.read_text('utf-8')):
                # 구글 글꼴은 브라우저마다 다른 CSS를 보내므로 해시를 고정할 수 없다.
                if 'fonts.g' not in tag:
                    with self.subTest(path=path.name, tag=tag):
                        self.assertIn('integrity="sha384-', tag)

    def test_openai_transfer_is_announced(self):
        for name in ('privacy', 'dream_interpreter', 'dream_combiner'):
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertContains(response, 'OpenAI')
                self.assertContains(response, reverse('privacy'))


class MigrationTests(TestCase):
    def test_models_and_migrations_match(self):
        call_command('makemigrations', check=True, dry_run=True, verbosity=0)

    def test_default_choices_exist_after_migrate(self):
        self.assertEqual(set(DreamType.objects.values_list('type', flat=True)), {'good', 'bad', 'normal'})
        self.assertEqual(Emotion.objects.count(), 8)


class SettingsTests(SimpleTestCase):
    def load(self, **env):
        """새 프로세스에서 settings를 불러온다. .env 파일의 값은 읽지 않게 한다."""
        code = (
            "import dotenv; dotenv.load_dotenv = lambda *a, **k: None\n"
            "import json; from dreamlens_project import settings as s; "
            "print(json.dumps({k: getattr(s, k) for k in dir(s) if k.isupper()}, default=str))"
        )
        ignored = ('DJANGO_', 'TRUSTED_PROXY_COUNT', 'NAVER_')
        base = {k: v for k, v in os.environ.items() if not k.startswith(ignored)}
        return subprocess.run(
            [sys.executable, '-c', code], cwd=settings.BASE_DIR,
            env={**base, 'PYTHONUTF8': '1', **env}, capture_output=True, encoding='utf-8',
        )

    def test_secret_key_is_required(self):
        result = self.load()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('DJANGO_SECRET_KEY', result.stderr)

    def test_debug_is_off_unless_enabled(self):
        for value, expected in (('', False), ('False', False), ('True', True)):
            with self.subTest(value=value):
                self.assertIs(self.values(DJANGO_DEBUG=value)['DEBUG'], expected)

    def values(self, **env):
        result = self.load(DJANGO_SECRET_KEY='x', **env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_https_is_on_by_default_in_production(self):
        values = self.values()
        for name in ('SECURE_SSL_REDIRECT', 'SESSION_COOKIE_SECURE', 'CSRF_COOKIE_SECURE'):
            self.assertIs(values[name], True)
        self.assertGreater(values['SECURE_HSTS_SECONDS'], 0)
        # 프록시가 없으면 위조할 수 있는 헤더를 믿지 않는다.
        self.assertNotIn('SECURE_PROXY_SSL_HEADER', values)

    def test_https_can_be_turned_off(self):
        for env in ({'DJANGO_DEBUG': 'True'}, {'DJANGO_HTTPS': 'False'}):
            with self.subTest(env=env):
                values = self.values(**env)
                self.assertIs(values['SECURE_SSL_REDIRECT'], False)
                self.assertEqual(values['SECURE_HSTS_SECONDS'], 0)

    def test_deploy_values_come_from_environment(self):
        values = self.values(
            DJANGO_ALLOWED_HOSTS='a.example, b.example', TRUSTED_PROXY_COUNT='1', NAVER_CLIENT_ID='naver-id',
        )
        self.assertEqual(values['ALLOWED_HOSTS'], ['a.example', 'b.example'])
        self.assertEqual(values['SECURE_PROXY_SSL_HEADER'], ['HTTP_X_FORWARDED_PROTO', 'https'])
        self.assertEqual(values['SOCIAL_AUTH_NAVER_KEY'], 'naver-id')
