from unittest import mock
from urllib.parse import parse_qs, urlsplit

from django.conf import settings
from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from social_django.models import UserSocialAuth

from ..models import Diary, Interpretation, User
from ..rate_limits import _client_ip
from .helpers import PASSWORD


class RegisterTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def register(self, **changes):
        data = {'username': 'dreamer', 'password': PASSWORD, 'password2': PASSWORD, 'nickname': '닉', **changes}
        return self.client.post(reverse('register_user'), data)

    def test_valid_registration(self):
        response = self.register(birth='2000-01-02', gender='여자')
        self.assertRedirects(response, reverse('login'))
        user = User.objects.get(username='dreamer')
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual((user.nickname, str(user.birth), user.gender), ('닉', '2000-01-02', '여자'))

    def test_invalid_input_creates_no_account(self):
        User.objects.create_user('taken', password=PASSWORD, nickname='t')
        cases = {
            'password': [{'password': p, 'password2': p} for p in ('1', '12345678', 'password', 'dreamer1')],
            'password2': [{'password2': 'different'}],
            'username': [{'username': u} for u in ('abc', 'bad <x>', 'taken', '')],
            'nickname': [{'nickname': ''}, {'nickname': 'n' * 51}],
            'birth': [{'birth': 'xx'}],
            'gender': [{'gender': '<b>'}],
        }
        for field, changes_list in cases.items():
            for changes in changes_list:
                with self.subTest(changes=changes):
                    response = self.register(**changes)
                    self.assertEqual(response.status_code, 200)
                    self.assertIn(field, response.context['form'].errors)
        self.assertEqual(User.objects.count(), 1)

    @override_settings(REGISTER_LIMIT=2)
    def test_limit_blocks_signup_and_hides_taken_username(self):
        User.objects.create_user('taken', password=PASSWORD, nickname='t')
        for _ in range(2):
            self.assertIn('username', self.register(username='taken').context['form'].errors)
        self.client.cookies.clear()
        for username in ('taken', 'dreamer'):
            with self.subTest(username=username):
                response = self.register(username=username)
                self.assertContains(response, '가입 시도가 너무 많습니다', status_code=429)
                self.assertFalse(response.context['form'].errors)
                self.assertNotContains(response, PASSWORD, status_code=429)
                self.assertContains(response, f'value="{username}"', status_code=429)
                self.assertGreater(int(response['Retry-After']), 0)
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(self.client.get(reverse('register_user')).status_code, 200)

    def test_login_after_registration_goes_to_main(self):
        referer = 'http://testserver' + reverse('register_user')
        response = self.client.get(reverse('login'), HTTP_REFERER=referer)
        self.assertEqual(response.context['next'], reverse('index'))


@override_settings(USERNAME_CHECK_LIMIT=2)
class UsernameCheckTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.time = mock.patch('dreamlens_core.rate_limits.time.time', return_value=1_800_000_000).start()
        self.addCleanup(mock.patch.stopall)
        User.objects.create_user('taken', password=PASSWORD, nickname='t')

    def check(self, username='taken', **extra):
        return self.client.get(reverse('check_username'), {'username': username}, **extra)

    def test_result(self):
        self.assertEqual(self.check().json(), {'exists': True})
        self.assertEqual(self.check('free').json(), {'exists': False})

    def test_limit_hides_result_until_window_ends(self):
        for name in ('user1', 'user2'):
            self.assertEqual(self.check(name).status_code, 200)
        self.client.cookies.clear()
        response = self.check()
        self.assertEqual(response.status_code, 429)
        self.assertNotIn('exists', response.json())
        self.assertGreater(int(response['Retry-After']), 0)
        self.assertEqual(self.check(REMOTE_ADDR='203.0.113.9').status_code, 200)
        self.time.return_value += settings.USERNAME_CHECK_WINDOW
        self.assertEqual(self.check().status_code, 200)


class MyPageTests(TestCase):
    new = 'other-Pass-82'

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user('member', password=PASSWORD, nickname='전')
        self.login()

    def login(self):
        self.client.force_login(self.user)

    def save(self, **data):
        response = self.client.post(reverse('mypage'), {'nickname': '후', **data})
        self.user.refresh_from_db()
        return response

    def test_profile_can_change_without_password(self):
        self.assertRedirects(self.save(birth='2000-01-02'), reverse('mypage'))
        self.assertEqual((self.user.nickname, str(self.user.birth)), ('후', '2000-01-02'))
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_password_change_needs_current_password(self):
        for current in ('', 'wrong'):
            with self.subTest(current=current):
                response = self.save(current_password=current, password=self.new, password2=self.new)
                self.assertIn('current_password', response.context['form'].errors)
                self.assertTrue(self.user.check_password(PASSWORD))
                self.assertEqual(self.user.nickname, '전')

    def test_weak_or_mismatched_password_is_rejected(self):
        for field, a, b in (('password', '1', '1'), ('password2', self.new, 'x'), ('password2', '', 'x')):
            with self.subTest(a=a, b=b):
                response = self.save(current_password=PASSWORD, password=a, password2=b)
                self.assertIn(field, response.context['form'].errors)
                self.assertTrue(self.user.check_password(PASSWORD))

    def test_password_change_keeps_only_current_session(self):
        other = self.client_class()
        other.force_login(self.user)
        response = self.save(current_password=PASSWORD, password=self.new, password2=self.new)
        self.assertRedirects(response, reverse('mypage'))
        self.assertTrue(self.user.check_password(self.new))
        self.assertEqual(other.get(reverse('mypage')).status_code, 302)

    def test_social_user_can_set_first_password(self):
        self.user.set_unusable_password()
        self.user.save()
        self.login()
        self.assertNotContains(self.client.get(reverse('mypage')), 'current_password')
        self.save(password=self.new, password2=self.new)
        self.assertTrue(self.user.check_password(self.new))

    @override_settings(LOGIN_MAX_FAILURES=2)
    def test_current_password_guessing_is_limited(self):
        for _ in range(2):
            self.save(current_password='wrong', password=self.new, password2=self.new)
        response = self.save(current_password=PASSWORD, password=self.new, password2=self.new)
        self.assertContains(response, '여러 번 틀렸습니다')
        self.assertTrue(self.user.check_password(PASSWORD))


class AccountDeleteTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user('member', password=PASSWORD, nickname='m')
        self.other = User.objects.create_user('other', password=PASSWORD, nickname='o')
        for user in (self.user, self.other):
            interpretation = Interpretation.objects.create(user=user, input_text='꿈', result='해몽')
            Diary.objects.create(user=user, interpretation=interpretation)
            UserSocialAuth.objects.create(user=user, provider='naver', uid=user.username)
        self.client.force_login(self.user)

    def delete(self, **data):
        return self.client.post(reverse('account_delete'), data)

    def assert_only_other_remains(self):
        for model in (Diary, Interpretation, UserSocialAuth):
            self.assertEqual(list(model.objects.values_list('user', flat=True)), [self.other.pk])
        self.assertEqual(list(User.objects.all()), [self.other])
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_deletes_only_own_data_and_logs_out(self):
        self.assertContains(self.delete(password=PASSWORD), '탈퇴가 완료')
        self.assert_only_other_remains()

    def test_wrong_password_or_get_deletes_nothing(self):
        self.client.get(reverse('account_delete'), {'password': PASSWORD})
        for data in ({'password': ''}, {'password': 'wrong'}, {'confirm': '탈퇴합니다'}):
            with self.subTest(data=data):
                self.assertIn('password', self.delete(**data).context['form'].errors)
        self.assertEqual(User.objects.count(), 2)

    @override_settings(LOGIN_MAX_FAILURES=2)
    def test_password_guessing_is_limited(self):
        for _ in range(2):
            self.delete(password='wrong')
        self.assertContains(self.delete(password=PASSWORD), '여러 번 틀렸습니다')
        self.assertEqual(User.objects.count(), 2)

    def test_social_user_confirms_with_text(self):
        self.user.set_unusable_password()
        self.user.save()
        self.client.force_login(self.user)
        self.assertIn('confirm', self.delete(confirm='네').context['form'].errors)
        self.assertEqual(User.objects.count(), 2)
        self.delete(confirm='탈퇴합니다')
        self.assert_only_other_remains()

    def test_login_is_required(self):
        self.client.logout()
        self.assertEqual(self.delete(password=PASSWORD).status_code, 302)
        self.assertEqual(User.objects.count(), 2)


@override_settings(LOGIN_MAX_FAILURES=3, LOGIN_MAX_FAILURES_PER_IP=5)
class LoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_superuser('admin1', password=PASSWORD, nickname='a')

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.time = mock.patch('dreamlens_core.rate_limits.time.time', return_value=1_800_000_000).start()
        self.addCleanup(mock.patch.stopall)

    def login(self, username='admin1', password='wrong', url='login', **extra):
        return self.client.post(reverse(url), {'username': username, 'password': password}, **extra)

    def test_repeated_failures_are_blocked_until_window_ends(self):
        self.assertEqual([self.login().status_code for _ in range(4)], [200, 200, 200, 429])
        response = self.login(password=PASSWORD)
        self.assertContains(response, '로그인 시도가 너무 많습니다', status_code=429)
        self.assertGreater(int(response['Retry-After']), 0)
        self.time.return_value += settings.LOGIN_LIMIT_WINDOW
        self.assertEqual(self.login(password=PASSWORD).status_code, 302)

    def test_other_ip_can_still_log_in(self):
        for _ in range(4):
            self.login()
        self.assertEqual(self.login(password=PASSWORD, REMOTE_ADDR='203.0.113.9').status_code, 302)

    def test_username_case_does_not_bypass_limit(self):
        codes = [self.login(username=u).status_code for u in ('admin1', 'ADMIN1', 'Admin1', 'aDMIN1')]
        self.assertEqual(codes[-1], 429)

    def test_many_accounts_from_one_ip_are_blocked(self):
        codes = [self.login(username=f'user{n}').status_code for n in range(6)]
        self.assertEqual(codes, [200] * 5 + [429])

    def test_success_does_not_count_as_failure(self):
        for _ in range(8):
            self.assertEqual(self.login(password=PASSWORD).status_code, 302)
        for _ in range(2):
            self.login()
        self.login(password=PASSWORD)
        self.assertEqual([self.login().status_code for _ in range(2)], [200, 200])

    def test_admin_login_is_limited_too(self):
        for _ in range(3):
            self.login(url='admin:login')
        self.assertEqual(self.login(password=PASSWORD, url='admin:login').status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_logout_needs_post(self):
        self.login(password=PASSWORD)
        self.assertEqual(self.client.get(reverse('logout')).status_code, 405)
        self.assertIn('_auth_user_id', self.client.session)
        self.assertRedirects(self.client.post(reverse('logout')), '/')
        self.assertNotIn('_auth_user_id', self.client.session)


class ClientIpTests(SimpleTestCase):
    def ip(self, remote, forwarded=None):
        extra = {'HTTP_X_FORWARDED_FOR': forwarded} if forwarded else {}
        return _client_ip(RequestFactory().get('/', REMOTE_ADDR=remote, **extra))

    @override_settings(TRUSTED_PROXY_COUNT=0)
    def test_forwarded_header_is_ignored_by_default(self):
        self.assertEqual(self.ip('203.0.113.1', '1.2.3.4'), '203.0.113.1')

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_only_value_added_by_trusted_proxy_is_used(self):
        self.assertEqual(self.ip('10.0.0.1', '1.2.3.4, 203.0.113.1'), '203.0.113.1')

    @override_settings(TRUSTED_PROXY_COUNT=0)
    def test_ipv6_is_grouped_by_64(self):
        self.assertEqual(self.ip('2001:db8::1'), self.ip('2001:db8::ffff'))


@override_settings(
    SOCIAL_AUTH_GOOGLE_OAUTH2_KEY='google-id', SOCIAL_AUTH_GOOGLE_OAUTH2_SECRET='s',
    SOCIAL_AUTH_KAKAO_KEY='kakao-id', SOCIAL_AUTH_NAVER_KEY='naver-id', SOCIAL_AUTH_NAVER_SECRET='s',
)
class SocialLoginTests(TestCase):
    """제공자 서버의 응답만 가짜로 바꾸고 로그인 시작부터 완료까지 확인한다."""
    profiles = {
        'google-oauth2': ('google.GoogleOAuth2', 'google-id', {
            'sub': '1', 'email': 'g@example.com', 'email_verified': True, 'name': 'G User',
        }),
        'kakao': ('kakao.KakaoOAuth2', 'kakao-id', {'id': 2, 'properties': {'nickname': '카카오'}}),
        'naver': ('naver.NaverOAuth2', 'naver-id', {'id': '3', 'email': 'n@example.com', 'username': '네이버'}),
    }

    def test_login_flow(self):
        for name, (path, client_id, profile) in self.profiles.items():
            with self.subTest(name=name):
                client = self.client_class()
                response = client.post(reverse('social:begin', args=[name]), {'next': reverse('mypage')})
                self.assertEqual(response.status_code, 302)
                query = parse_qs(urlsplit(response['Location']).query)
                self.assertEqual(query['client_id'], [client_id])
                state = query.get('state') or parse_qs(urlsplit(query['redirect_uri'][0]).query)['redirect_state']

                backend = f'social_core.backends.{path}'
                token = {'access_token': 'token', 'token_type': 'bearer'}
                with (
                    mock.patch(f'{backend}.request_access_token', return_value=token),
                    mock.patch(f'{backend}.user_data', return_value=profile),
                ):
                    response = client.get(
                        reverse('social:complete', args=[name]),
                        {'code': 'c', 'state': state[0], 'redirect_state': state[0]},
                    )
                self.assertRedirects(response, reverse('mypage'))
        self.assertEqual(User.objects.count(), 3)

    def test_login_page_starts_social_login_with_post(self):
        self.assertEqual(self.client.get(reverse('social:begin', args=['naver'])).status_code, 405)
        response = self.client.get(reverse('login'))
        for name in self.profiles:
            self.assertContains(response, f'formaction="{reverse("social:begin", args=[name])}"')
