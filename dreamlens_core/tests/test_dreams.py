import json
import os
import tempfile
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import faiss
import httpx
import numpy as np
import openai
from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from django.core.management import call_command
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from .. import ai, dream_data
from ..models import Interpretation, User
from ..views import dreams
from .helpers import ANSWER, ai_reply


@override_settings(
    AI_DREAM_MAX_LENGTH=20,
    AI_KEYWORD_MAX_LENGTH=5,
    AI_RATE_LIMITS={'anonymous': {'hour': 2, 'day': 3}, 'user': {'hour': 3, 'day': 10}},
    AI_GLOBAL_DAILY_LIMIT=100,
)
class AiLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

        # 시간 경계에서 테스트가 흔들리지 않도록 시각을 고정한다.
        self.time = mock.patch('dreamlens_core.rate_limits.time.time', return_value=1_800_000_000).start()
        self.openai = mock.patch.object(ai, 'get_client').start().return_value
        self.load_index = mock.patch.object(dreams, 'load_index').start()
        mock.patch.object(ai, 'load_categories', return_value=(['사람'], ['가족'])).start()
        mock.patch.object(ai, 'search_similar_dreams', return_value=[{'꿈': '꿈', '해몽': '해몽'}]).start()
        self.addCleanup(mock.patch.stopall)

        self.chat = self.openai.chat.completions.create
        self.chat.return_value = ai_reply(ANSWER)
        self.embed = self.openai.embeddings.create
        self.embed.return_value = SimpleNamespace(data=[SimpleNamespace(embedding=[0.0])])

    def interpret(self, text='꿈', **extra):
        return self.client.post(reverse('dream_interpreter'), {'input_text': text}, **extra)

    def combine(self, *keywords, **extra):
        data = {f'kw{i}': k for i, k in enumerate(keywords, 1)}
        return self.client.post(reverse('dream_combiner'), data, **extra)

    def test_normal_requests_work(self):
        self.assertContains(self.interpret('가' * 20), '해몽 결과')
        self.assertContains(self.combine('돼지', '용'), '해몽 결과')
        for call in self.chat.call_args_list:
            self.assertEqual(call.kwargs['model'], settings.AI_MODEL)
            self.assertEqual(call.kwargs['max_completion_tokens'], settings.AI_MAX_OUTPUT_TOKENS)
            # 새 모델이 거부할 수 있는 옵션은 보내지 않는다.
            self.assertTrue({'temperature', 'max_tokens'}.isdisjoint(call.kwargs))

    def test_share_text_uses_current_origin(self):
        # 공유 문구에는 고정된 도메인 대신 현재 접속한 주소를 넣는다.
        response = self.interpret('가' * 20)
        self.assertNotContains(response, 'www.dreamlens.com')
        self.assertContains(response, 'window.location.origin')

    @override_settings(AI_RATE_LIMITS={k: {'hour': 99, 'day': 99} for k in ('anonymous', 'user')})
    def test_openai_failure_shows_message_without_details(self):
        request = httpx.Request('POST', 'https://api.openai.com')
        errors = [
            openai.OpenAIError('secret-detail'),
            openai.APITimeoutError(request),
            openai.RateLimitError('secret-detail', response=httpx.Response(429, request=request), body=None),
        ]
        cases = [(self.embed, self.interpret), (self.chat, self.interpret), (self.chat, lambda: self.combine('용'))]
        for error in errors:
            for target, send in cases:
                target.side_effect = error
                with self.subTest(error=error, target=target), self.assertLogs(dreams.logger, 'ERROR'):
                    response = send()
                    self.assertContains(response, '답변을 생성하는 데 실패', status_code=503)
                    self.assertNotContains(response, 'secret-detail', status_code=503)
                target.side_effect = None

    @override_settings(AI_RATE_LIMITS={k: {'hour': 99, 'day': 99} for k in ('anonymous', 'user')})
    def test_malformed_answer_is_not_shown_or_saved(self):
        self.login_user()
        broken = json.dumps(ANSWER)[:-5]
        for reply in (ai_reply(None), ai_reply(broken, 'length'), ai_reply({'summary': 's'}),
                      ai_reply({**ANSWER, 'interpretation': ' '}), ai_reply('[]')):
            self.chat.return_value = reply
            for send in (self.interpret, lambda: self.combine('용')):
                with self.subTest(reply=reply), self.assertLogs(dreams.logger, 'ERROR'):
                    response = send()
                    self.assertContains(response, '답변을 생성하는 데 실패', status_code=503)
                    self.assertNotContains(response, '내 일기장에 추가', status_code=503)
        self.assertFalse(Interpretation.objects.exists())

    def test_answer_is_saved_and_keywords_fit_column(self):
        self.login_user()
        self.chat.return_value = ai_reply({**ANSWER, 'keywords': ['가' * 90, '나' * 90, ' 다, 라 ', '', '마']})
        response = self.interpret()
        saved = Interpretation.objects.get()
        self.assertEqual(saved.keywords, f"{'가' * 30}, {'나' * 30}, 다")
        self.assertEqual((saved.result, saved.summary), ('해몽 결과', '요약'))
        self.assertEqual(response.context['interpretation'], saved)
        self.assertContains(response, '대분류: 사람\n소분류: 가족')

    def test_dream_is_kept_in_session_only_until_login(self):
        self.interpret('비회원 꿈')
        self.assertEqual(self.client.session['saved_dream'], '비회원 꿈')
        self.login_user()
        self.assertContains(self.client.get(reverse('dream_interpreter')), '비회원 꿈')
        self.assertNotIn('saved_dream', self.client.session)
        self.interpret('회원 꿈')
        self.assertNotIn('saved_dream', self.client.session)

    def test_missing_api_key_shows_message(self):
        mock.patch.stopall()
        ai.get_client.cache_clear()
        self.addCleanup(ai.get_client.cache_clear)
        with (
            mock.patch.dict(os.environ), override_settings(OPENAI_API_KEY=None),
            self.assertLogs(dreams.logger, 'ERROR'),
        ):
            os.environ.pop('OPENAI_API_KEY', None)
            self.assertEqual(self.combine('용').status_code, 503)

    def test_answer_format_is_requested(self):
        self.interpret()
        schema = self.chat.call_args.kwargs['response_format']['json_schema']
        self.assertTrue(schema['strict'])
        self.assertEqual(schema['schema']['required'], list(ANSWER))

    def test_references_are_shown_and_sent_to_prompt(self):
        items = [
            {'대분류': '사람', '소분류': '가족', '꿈': '돈을 받는 꿈', '해몽': '재물이 들어옵니다'},
            # 분류가 없는 데이터와 스크립트가 든 꿈
            {'꿈': '</script><script>alert(1)</script>', '해몽': '조심하세요'},
        ]
        search = mock.patch.object(ai, 'search_similar_dreams', return_value=items).start()

        response = self.interpret()

        self.assertContains(response, 'AI에 참고 자료로 전달한 꿈 2개')
        self.assertContains(response, '사람 · 가족')
        self.assertContains(response, '돈을 받는 꿈')
        self.assertContains(response, '재물이 들어옵니다')
        self.assertContains(response, '&lt;/script&gt;&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertNotContains(response, '</script><script>alert(1)</script>')
        prompt = self.chat.call_args.kwargs['messages'][1]['content']
        self.assertIn('1. 꿈: 돈을 받는 꿈\n   해몽: 재물이 들어옵니다', prompt)
        self.assertIn('2. 꿈: </script><script>alert(1)</script>\n   해몽: 조심하세요', prompt)
        search.assert_called_once()
        self.assertEqual(self.embed.call_count, 1)
        self.assertEqual(self.chat.call_count, 1)

    def test_no_references_hides_card(self):
        mock.patch.object(ai, 'search_similar_dreams', return_value=[]).start()

        response = self.interpret()

        self.assertContains(response, '해몽 결과')
        self.assertNotContains(response, 'references-card')

    def test_missing_dream_database_does_not_use_quota(self):
        self.load_index.side_effect = dream_data.DreamDataError
        with self.assertLogs(dreams.logger, 'ERROR'):
            for _ in range(3):
                self.assertEqual(self.interpret().status_code, 503)
        self.load_index.side_effect = None
        self.assertEqual(self.interpret().status_code, 200)

    def login_user(self):
        user = User.objects.create_user('u', password='pw', nickname='u')
        self.client.force_login(user)

    def test_too_long_input_never_reaches_openai(self):
        self.assertContains(self.interpret('가' * 21), '20자 이내', status_code=400)
        self.assertNotIn('saved_dream', self.client.session)
        self.assertContains(self.combine('용', '가' * 6), '5자 이내', status_code=400)
        self.embed.assert_not_called()
        self.chat.assert_not_called()

    def test_line_break_counts_as_one_character(self):
        self.assertEqual(self.interpret('가' * 10 + '\r\n' + '나' * 9).status_code, 200)

    def test_missing_input_does_not_use_quota(self):
        for _ in range(5):
            response = self.client.post(reverse('dream_interpreter'), {})
            self.assertContains(response, '꿈 내용을 입력해주세요')
        self.assertEqual(self.interpret().status_code, 200)

    def test_anonymous_limit_is_shared_by_both_features(self):
        self.interpret()
        self.combine('용')
        calls = self.chat.call_count
        for response in (self.interpret(), self.combine('용')):
            self.assertContains(response, '이용 한도를 초과', status_code=429)
            self.assertGreater(int(response['Retry-After']), 0)
        self.assertEqual(self.chat.call_count, calls)
        self.assertEqual(self.embed.call_count, 1)

    def test_clearing_cookies_does_not_reset_limit(self):
        for _ in range(2):
            self.combine('용')
        self.client.cookies.clear()
        self.assertEqual(self.combine('용').status_code, 429)
        self.assertEqual(self.combine('용', REMOTE_ADDR='203.0.113.9').status_code, 200)

    def test_hourly_limit_resets_but_daily_limit_remains(self):
        for _ in range(2):
            self.combine('용')
        self.assertEqual(self.combine('용').status_code, 429)
        self.time.return_value += 3600
        self.assertEqual(self.combine('용').status_code, 200)
        self.assertEqual(self.combine('용').status_code, 429)

    def test_logged_in_user_is_limited_across_ips(self):
        self.login_user()
        codes = [self.combine('용', REMOTE_ADDR=f'203.0.113.{n}').status_code for n in range(4)]
        self.assertEqual(codes, [200, 200, 200, 429])

    @override_settings(AI_GLOBAL_DAILY_LIMIT=2)
    def test_global_limit_covers_all_clients(self):
        codes = [self.combine('용', REMOTE_ADDR=f'203.0.113.{n}').status_code for n in range(3)]
        self.assertEqual(codes, [200, 200, 429])


class DreamDataTests(SimpleTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name, 'meta_dream.json')
        for name, value in (('METADATA_PATH', self.path), ('INDEX_PATH', Path(folder.name, 'dream.index'))):
            patcher = mock.patch.object(dream_data, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.clear()
        self.addCleanup(self.clear)

    def clear(self):
        for load in (dream_data.load_metadata, dream_data.load_index, dream_data.load_dictionary):
            load.cache_clear()

    def write(self, *items):
        self.path.write_text(json.dumps(items), 'utf-8')

    def render(self, **params):
        request = RequestFactory().get('/dict/', params)
        request.user = AnonymousUser()
        return dreams.dream_dict(request)

    def test_missing_or_broken_data_shows_message_until_fixed(self):
        for content in (None, '{'):
            if content:
                self.path.write_text(content, 'utf-8')
            with self.subTest(content=content), self.assertLogs(dreams.logger, 'ERROR'):
                self.assertContains(self.render(), '불러올 수 없습니다', status_code=503)
        self.write({'대분류': '동물', '소분류': '용', '꿈': '용꿈', '해몽': '성공'})
        self.assertEqual(self.render().status_code, 200)

    def test_filter_works(self):
        self.write(
            {'대분류': '"동물"', '소분류': '용', '꿈': '용꿈', '해몽': '성공'},
            {'대분류': '사람', '소분류': '가족', '꿈': '가족꿈', '해몽': '화목'},
        )
        response = self.render(category='동물', subcategory='용')
        self.assertContains(response, '용꿈')
        self.assertNotContains(response, '가족')
        self.assertContains(self.render(category='없음', subcategory='용'), '선택해주세요')

    def test_file_is_read_once(self):
        self.write({'대분류': '동물', '소분류': '용', '꿈': '용꿈', '해몽': '성공'})
        self.render()
        self.path.unlink()
        self.assertEqual(self.render().status_code, 200)

    def test_search_skips_empty_slots(self):
        self.write({'꿈': '용꿈'})
        index = faiss.IndexFlatL2(2)
        index.add(np.zeros((1, 2), 'float32'))
        faiss.write_index(index, str(dream_data.INDEX_PATH))
        self.assertEqual(dream_data.search_similar_dreams(np.zeros((1, 2), 'float32')), [{'꿈': '용꿈'}])

    def test_index_must_match_metadata(self):
        self.write()
        index = faiss.IndexFlatL2(2)
        index.add(np.zeros((1, 2), 'float32'))
        faiss.write_index(index, str(dream_data.INDEX_PATH))
        with self.assertRaises(dream_data.DreamDataError):
            dream_data.load_index()

    def test_build_command_creates_files_the_app_reads(self):
        source = self.path.with_name('dream.json')
        source.write_text(json.dumps({'"동물"': {'용': [{'꿈': '"용꿈"', '해몽': '성공'}, {'꿈': '', '해몽': 'x'}]}}), 'utf-8')
        command = 'dreamlens_core.management.commands.build_dream_index'
        with (
            mock.patch(f'{command}.SOURCE_PATH', source),
            mock.patch(f'{command}.METADATA_PATH', dream_data.METADATA_PATH),
            mock.patch(f'{command}.INDEX_PATH', dream_data.INDEX_PATH),
            mock.patch(f'{command}.embed', return_value=np.ones((1, 2), 'float32')),
        ):
            call_command('build_dream_index', stdout=StringIO())
        self.assertEqual(dream_data.load_dictionary(), {
            '동물': {'용': [{'대분류': '동물', '소분류': '용', '꿈': '용꿈', '해몽': '성공'}]},
        })
        self.assertEqual(dream_data.load_index().ntotal, 1)
