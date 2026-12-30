from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .. import ai
from ..models import Diary, DreamType, Emotion, Interpretation, User
from ..views import dreams
from .helpers import ANSWER


class DiaryAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user('owner', password='pw', nickname='o')
        cls.other = User.objects.create_user('other', password='pw', nickname='x')
        cls.emotion = Emotion.objects.create(icon='😀', name='기쁨')
        cls.dream_type = DreamType.objects.get(type='good')
        cls.interpretation = Interpretation.objects.create(
            user=cls.owner, input_text='비밀 꿈', result='비밀 해몽', keywords='a, b', summary='s',
        )
        cls.diary = Diary.objects.create(
            user=cls.owner, interpretation=cls.interpretation,
            emotion=cls.emotion, dream_type=cls.dream_type,
        )

    def login(self, user):
        self.client.force_login(user)

    def write_data(self, **changes):
        return {
            'interpret_pk': self.interpretation.pk, 'date': '2026-01-01',
            'dream_type': self.dream_type.pk, 'emotion': self.emotion.pk, **changes,
        }

    def test_anonymous_cannot_delete(self):
        response = self.client.post(reverse('diary_delete'), {'pk': self.diary.pk})
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('diary_delete')}")
        self.assertTrue(Diary.objects.filter(pk=self.diary.pk).exists())

    def test_other_user_cannot_delete(self):
        self.login(self.other)
        response = self.client.post(reverse('diary_delete'), {'pk': self.diary.pk})
        self.assertContains(response, '삭제 실패')
        self.assertTrue(Diary.objects.filter(pk=self.diary.pk).exists())

    def test_owner_can_delete(self):
        self.login(self.owner)
        response = self.client.post(reverse('diary_delete'), {'pk': self.diary.pk})
        self.assertContains(response, '삭제 성공')
        self.assertFalse(Diary.objects.filter(pk=self.diary.pk).exists())

    def test_delete_handles_bad_requests(self):
        self.login(self.owner)
        self.assertEqual(self.client.get(reverse('diary_delete')).status_code, 200)
        for data in ({}, {'pk': ''}, {'pk': 'abc'}):
            with self.subTest(data=data):
                self.assertContains(self.client.post(reverse('diary_delete'), data), '삭제 실패')
        self.assertTrue(Diary.objects.filter(pk=self.diary.pk).exists())

    def test_other_user_cannot_read_interpretation(self):
        self.login(self.other)
        response = self.client.post(reverse('diary_write'), {'interpret_pk': self.interpretation.pk})
        self.assertNotContains(response, '비밀', status_code=404)

    def test_other_user_cannot_attach_interpretation(self):
        self.login(self.other)
        response = self.client.post(reverse('diary_writeOk'), self.write_data())
        self.assertEqual(response.status_code, 404)
        self.assertFalse(Diary.objects.filter(user=self.other).exists())

    def test_anonymous_cannot_write(self):
        for name in ('diary_write', 'diary_writeOk'):
            with self.subTest(name=name):
                response = self.client.post(reverse(name), self.write_data())
                self.assertRedirects(response, f"{reverse('login')}?next={reverse(name)}")
        self.assertEqual(Diary.objects.count(), 1)

    def test_owner_can_write(self):
        self.login(self.owner)
        response = self.client.post(reverse('diary_write'), {'interpret_pk': self.interpretation.pk})
        self.assertContains(response, '비밀 해몽')
        response = self.client.post(reverse('diary_writeOk'), self.write_data())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Diary.objects.filter(interpretation=self.interpretation).count(), 2)

    def test_write_handles_bad_requests(self):
        self.login(self.owner)
        self.assertEqual(self.client.get(reverse('diary_writeOk')).status_code, 200)
        for pk in ('', 'abc', '999999'):
            with self.subTest(pk=pk):
                response = self.client.post(reverse('diary_writeOk'), self.write_data(interpret_pk=pk))
                self.assertEqual(response.status_code, 404)
        # 입력 오류가 있으면 저장하지 않고 작성 화면을 다시 보여준다.
        response = self.client.post(reverse('diary_writeOk'), self.write_data(emotion=''))
        self.assertTemplateUsed(response, 'diary/write.html')
        self.assertTrue(response.context['form'].errors)
        self.assertEqual(Diary.objects.count(), 1)


class DiaryStabilityTests(TestCase):
    """잘못된 주소나 입력, 일부가 삭제된 일기에도 서버 오류(500)가 나지 않아야 한다."""

    def setUp(self):
        self.user = User.objects.create_user('writer', password='pw', nickname='w')
        self.emotion = Emotion.objects.create(icon='🧪', name='시험')
        self.dream_type = DreamType.objects.get(type='good')
        self.diary = self.add_diary('돈, 집')
        self.client.force_login(self.user)
        self.month = timezone.localdate().strftime('%Y%m')

    def add_diary(self, keywords, **changes):
        interpretation = Interpretation.objects.create(
            user=self.user, input_text='꿈', result='해몽', keywords=keywords)
        return Diary.objects.create(**{
            'user': self.user, 'interpretation': interpretation,
            'emotion': self.emotion, 'dream_type': self.dream_type, **changes,
        })

    def update(self, **changes):
        data = {'date': '2026-01-01', 'dream_type': self.dream_type.pk, 'emotion': self.emotion.pk, **changes}
        response = self.client.post(reverse('diary_update', args=[self.diary.pk]), data)
        self.diary.refresh_from_db()
        return response

    def test_impossible_month_returns_404(self):
        for name in ('diary_list', 'report'):
            for month in (0, 13, 202600, 202613, 189912, 210101, 999912, 10 ** 30):
                with self.subTest(name=name, month=month):
                    self.assertEqual(self.client.get(reverse(name, args=[month])).status_code, 404)
            for month in (190001, 202612, 210012):
                with self.subTest(name=name, month=month):
                    self.assertEqual(self.client.get(reverse(name, args=[month])).status_code, 200)

    def test_update_url_without_diary_returns_404(self):
        self.assertEqual(self.client.get('/diary/updateOk/').status_code, 404)

    def test_valid_update_is_saved(self):
        self.assertContains(self.update(), '수정 성공')
        self.assertEqual(str(timezone.localtime(self.diary.date).date()), '2026-01-01')

    def test_invalid_update_shows_form_again(self):
        before = self.diary.date
        tomorrow = timezone.localdate() + timedelta(days=1)
        for changes in ({'emotion': ''}, {'dream_type': '999'}, {'date': 'x'}, {'date': '0001-01-01'},
                        {'date': '1899-12-31'}, {'date': tomorrow}):
            with self.subTest(changes=changes):
                response = self.update(**changes)
                self.assertTemplateUsed(response, 'diary/update.html')
                self.assertIn(next(iter(changes)), response.context['form'].errors)
                self.assertEqual(self.diary.date, before)

    def test_today_can_be_selected(self):
        self.assertContains(self.update(date=timezone.localdate()), '수정 성공')

    def test_head_requests_work(self):
        urls = [reverse('dream_interpreter'), reverse('diary_write'), reverse('diary_update', args=[self.diary.pk])]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.head(url).status_code, 200)

    def test_report_with_deleted_relations(self):
        self.add_diary('물', interpretation=None)
        self.add_diary(None)
        self.add_diary('불', emotion=None, dream_type=None)
        response = self.client.get(reverse('report', args=[self.month]))
        self.assertEqual(response.context['emotion_keywords'], {str(self.emotion): ['돈', '집']})
        chart_data = response.context['chart_data']
        self.assertEqual(dict(chart_data['dreamTypes']), {'길몽': 3, '미분류': 1})
        self.assertEqual(dict(chart_data['emotions']), {str(self.emotion): 3, '💭 기록 없음': 1})
        self.assertEqual(dict(chart_data['keywords']), {'돈': 1, '집': 1, '불': 1})

    def test_report_shows_top_three_keywords_per_emotion(self):
        self.add_diary('돈, 집, 물')
        self.add_diary('돈, 물, 불')
        self.add_diary('돈, 물')
        response = self.client.get(reverse('report', args=[self.month]))
        self.assertEqual(response.context['emotion_keywords'], {str(self.emotion): ['돈', '물', '집']})


class DiaryListColorTests(TestCase):
    def test_color_follows_dream_type(self):
        user = User.objects.create_user('u', password='pw', nickname='u')
        self.client.force_login(user)
        url = reverse('diary_list', args=[timezone.localdate().strftime('%Y%m')])
        for name in ('good', 'bad', 'normal'):
            with self.subTest(name=name):
                Diary.objects.all().delete()
                Diary.objects.create(user=user, dream_type=DreamType.objects.get(type=name))
                cells = [cell for week in self.client.get(url).context['weeks'] for cell in week]
                self.assertEqual([cell['color'] for cell in cells if cell['color']], [name])


class ScriptInjectionTests(TestCase):
    payload = '</script><script>alert(1)</script>'

    def setUp(self):
        user = User.objects.create_user('writer', password='pw', nickname='w')
        interpretation = Interpretation.objects.create(
            user=user, input_text='</script><b>', result='r', keywords=self.payload,
        )
        Diary.objects.create(
            user=user, interpretation=interpretation,
            emotion=Emotion.objects.create(icon='😀', name=self.payload),
            dream_type=DreamType.objects.get(type='good'),
        )
        self.client.force_login(user)
        self.month = timezone.localdate().strftime('%Y%m')

    def test_report_escapes_keywords_and_emotions(self):
        response = self.client.get(reverse('report', args=[self.month]))
        self.assertNotContains(response, self.payload)
        self.assertContains(response, 'id="chartData"')

    def test_diary_list_escapes_dream_text(self):
        response = self.client.get(reverse('diary_list', args=[self.month]))
        self.assertNotContains(response, '</script><b>')
        self.assertContains(response, 'id="entriesByDayData"')

    def test_share_text_is_not_embedded_in_script(self):
        cache.clear()
        answer = {**ANSWER, 'interpretation': '첫 줄\n둘째 줄\\', 'keywords': ';alert(1)//'}
        with (
            mock.patch.object(dreams, 'load_index'),
            mock.patch.object(ai, 'interpret_dream', return_value=answer),
        ):
            response = self.client.post(reverse('dream_interpreter'), {'input_text': '꿈'})
        self.assertNotContains(response, "'첫 줄")
        self.assertContains(response, r'"\uccab \uc904\n\ub458\uc9f8 \uc904\\"')
