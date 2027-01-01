import json
import os
import subprocess
import sys
from io import StringIO
from unittest import mock

from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from .. import ai, dream_data
from ..demo import answers
from ..demo.vectors import DATA_PATH
from ..management.commands.seed_demo import DEMO_PASSWORD, DEMO_USERNAME
from ..models import Diary, DreamEmbedding, Interpretation, User
from ..months import Month
from .helpers import PASSWORD

NOT_MATCHED = '회사에서 발표를 했어요'


def load_items():
    return json.loads(DATA_PATH.read_text(encoding='utf-8'))


def clear_demo_caches():
    dream_data.load_metadata.cache_clear()
    dream_data.load_index.cache_clear()
    dream_data.load_dictionary.cache_clear()


@override_settings(DEMO_MODE=True, AI_EMBEDDING_MODEL='demo-ngram')
class DemoTests(TestCase):
    def setUp(self):
        cache.clear()
        clear_demo_caches()
        self.addCleanup(cache.clear)
        self.addCleanup(clear_demo_caches)

        # 데모에서 OpenAI를 부르면 테스트가 실패한다.
        mock.patch.object(ai, 'get_client', side_effect=AssertionError("데모에서 OpenAI를 호출했습니다")).start()
        self.addCleanup(mock.patch.stopall)

        self.items = load_items()
        self.user = User.objects.create_user('dreamer', password=PASSWORD, nickname='닉')

    def test_every_example_finds_its_own_item_first(self):
        for item in self.items:
            with self.subTest(dream=item['꿈']):
                self.assertEqual(answers.find_examples(item['예문'])[0], item)

    def test_interpretation_is_saved_for_logged_in_user(self):
        self.client.force_login(self.user)
        item = self.items[0]

        response = self.client.post(reverse('dream_interpreter'), {'input_text': item['예문']})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['answer']['interpretation'], item['답변'])
        self.assertContains(response, '예시 답변')
        saved = Interpretation.objects.get(user=self.user)
        self.assertEqual((saved.input_text, saved.result), (item['예문'], item['답변']))

    def test_result_lists_examples_without_ai_wording(self):
        response = self.client.post(reverse('dream_interpreter'), {'input_text': self.items[0]['예문']})

        self.assertContains(response, '입력과 비슷한 예시 꿈')
        self.assertNotContains(response, 'AI에 참고 자료로')
        self.assertNotContains(response, 'AI가 답변에 실제로 반영')

    def test_unmatched_dream_shows_message_and_saves_nothing(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse('dream_interpreter'), {'input_text': NOT_MATCHED})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '예시 데이터에 없는 꿈입니다. 위 예시를 눌러보세요.')
        self.assertFalse(Interpretation.objects.exists())

    def test_interpret_page_offers_examples(self):
        response = self.client.get(reverse('dream_interpreter'))

        self.assertEqual(len(response.context['demo_examples']), 5)
        self.assertContains(response, 'class="demo-example"', count=5)

    def test_combine_with_known_keywords(self):
        response = self.client.post(reverse('dream_combiner'), {'kw1': '용', 'kw2': '돼지'})

        self.assertEqual(response.status_code, 200)
        interpretation = response.context['answer']['interpretation']
        self.assertIn('용: ', interpretation)
        self.assertIn('돼지: ', interpretation)
        self.assertNotIn('예시 데이터에 없는 키워드입니다.', interpretation)

    def test_combine_with_unmatched_keyword_shows_message(self):
        response = self.client.post(reverse('dream_combiner'), {'kw1': NOT_MATCHED})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '예시 데이터에 없는 키워드입니다. 용, 돼지, 바다 같은 키워드를 넣어보세요.')

    def test_dictionary_page_loads(self):
        self.assertEqual(self.client.get(reverse('dream_dict')).status_code, 200)
        category = self.items[0]['대분류']
        self.assertEqual(self.client.get(reverse('dream_dict'), {'category': category}).status_code, 200)

    def test_login_hides_social_login_and_shows_demo_account(self):
        response = self.client.get(reverse('login'))

        self.assertNotContains(response, 'btn-social')
        self.assertContains(response, '데모 계정: demo / dream-demo-1234')

    def test_demo_pages_do_not_mention_openai_transfer(self):
        for name in ('dream_interpreter', 'dream_combiner'):
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertContains(response, 'demo-banner')
                self.assertNotContains(response, 'OpenAI로 전송')

    def test_results_are_not_presented_as_ai(self):
        # 예시를 보여주는 데 횟수 제한이 걸리지 않는지도 함께 확인한다.
        for _ in range(settings.AI_RATE_LIMITS['anonymous']['hour'] + 1):
            dream = self.client.post(reverse('dream_interpreter'), {'input_text': self.items[0]['예문']})
        combined = self.client.post(reverse('dream_combiner'), {'kw1': '용'})
        for response in (dream, combined):
            self.assertContains(response, '예시 답변')
            self.assertNotContains(response, 'AI가')

    def test_seed_demo_creates_diaries_once(self):
        call_command('seed_demo', stdout=StringIO())
        demo = User.objects.get(username=DEMO_USERNAME)
        count = demo.diaries.count()
        self.assertTrue(0 < count <= 14)

        call_command('seed_demo', stdout=StringIO())
        self.assertEqual(demo.diaries.count(), count)

    def test_seeded_account_can_log_in_and_see_reports(self):
        call_command('seed_demo', stdout=StringIO())

        self.assertTrue(self.client.login(username=DEMO_USERNAME, password=DEMO_PASSWORD))
        self.assertEqual(self.client.get(reverse('report_base'), follow=True).status_code, 200)
        self.assertEqual(self.client.get(reverse('report', args=[Month.current().yyyymm])).status_code, 200)
        self.assertEqual(self.client.get(reverse('diary_list_base'), follow=True).status_code, 200)

    def test_seed_demo_saves_an_embedding_for_every_diary(self):
        call_command('seed_demo', stdout=StringIO())
        demo = User.objects.get(username=DEMO_USERNAME)

        self.assertEqual(DreamEmbedding.objects.filter(interpretation__user=demo).count(), demo.diaries.count())

    # demo_settings.py의 SIMILAR_DREAM_MIN_SCORE와 같은 값
    @override_settings(SIMILAR_DREAM_MIN_SCORE=0.25)
    def test_seeded_account_sees_similar_diary_for_dragon_example(self):
        call_command('seed_demo', stdout=StringIO())
        self.assertTrue(self.client.login(username=DEMO_USERNAME, password=DEMO_PASSWORD))
        dragon = self.items[0]
        variant = Diary.objects.get(interpretation__input_text='작은 용이 구름을 뚫고 하늘로 올라가는 모습을 봤어요.')

        response = self.client.post(reverse('dream_interpreter'), {'input_text': dragon['예문']})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'similar-dream-link')
        self.assertContains(response, variant.get_absolute_url())
        self.assertIn(variant, response.context['similar_diaries'])

    def test_build_dream_index_is_refused(self):
        with self.assertRaisesMessage(CommandError, '데모 모드'):
            call_command('build_dream_index', stdout=StringIO())


@override_settings(DEMO_MODE=False)
class OutsideDemoTests(TestCase):
    def test_seed_demo_is_refused_and_creates_no_user(self):
        with self.assertRaises(CommandError):
            call_command('seed_demo', stdout=StringIO())
        self.assertFalse(User.objects.filter(username=DEMO_USERNAME).exists())

    def test_pages_have_no_demo_banner(self):
        for name in ('dream_interpreter', 'dream_combiner', 'privacy', 'login'):
            with self.subTest(name=name):
                self.assertNotContains(self.client.get(reverse(name)), 'demo-banner')


class DemoSettingsTests(SimpleTestCase):
    def test_demo_settings_ignore_hostile_environment(self):
        code = (
            "import dotenv; dotenv.load_dotenv = lambda *a, **k: None\n"
            "import json; from dreamlens_project import demo_settings as s; "
            "print(json.dumps({'DEBUG': s.DEBUG, 'DEMO_MODE': s.DEMO_MODE, 'ALLOWED_HOSTS': s.ALLOWED_HOSTS, "
            "'OPENAI_API_KEY': s.OPENAI_API_KEY, 'ENGINE': s.DATABASES['default']['ENGINE']}))"
        )
        result = subprocess.run(
            [sys.executable, '-c', code], cwd=settings.BASE_DIR,
            env={**os.environ, 'PYTHONUTF8': '1', 'DJANGO_DEBUG': 'False', 'OPENAI_API_KEY': 'x',
                 'DJANGO_ALLOWED_HOSTS': 'evil.example'},
            capture_output=True, encoding='utf-8',
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            'DEBUG': True, 'DEMO_MODE': True, 'ALLOWED_HOSTS': ['127.0.0.1', 'localhost'],
            'OPENAI_API_KEY': '', 'ENGINE': 'django.db.backends.sqlite3',
        })
