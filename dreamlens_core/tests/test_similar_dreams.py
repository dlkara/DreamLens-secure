from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

import numpy as np
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .. import ai
from ..models import Diary, DreamEmbedding, Interpretation, User
from ..similar_dreams import find_similar_diaries, find_similar_to_diary, save_embedding
from ..views import dreams
from .helpers import ANSWER, PASSWORD, ai_reply

MODEL = 'test-model'


def vec(*values):
    return np.array(values, dtype='float32')


def answer_with(vector):
    """해몽 결과 흉내. 실제 ai.interpret_dream과 같이 벡터를 함께 돌려준다."""
    return {**ANSWER, 'keywords': '돈, 집, 물', 'references': [], 'summary': '요약', 'vector': vector}


@override_settings(AI_EMBEDDING_MODEL=MODEL, SIMILAR_DREAM_MIN_SCORE=0.4, SIMILAR_DREAM_SEARCH_LIMIT=1000)
class SimilarDreamTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user('member', password=PASSWORD, nickname='m')
        self.other = User.objects.create_user('other', password=PASSWORD, nickname='o')
        self.query = vec(1, 0, 0)

    def interpretation(self, user=None, vector=None, model=MODEL, text='꿈', created=None):
        interpretation = Interpretation.objects.create(
            user=user or self.user, input_text=text, result='해몽',
        )
        if created is not None:
            Interpretation.objects.filter(pk=interpretation.pk).update(created_at=created)
        if vector is not None:
            DreamEmbedding.objects.create(
                interpretation=interpretation, model=model, vector=np.asarray(vector, '<f4').tobytes(),
            )
        return interpretation

    def diary(self, interpretation, user=None, date=None):
        return Diary.objects.create(
            user=user or interpretation.user, interpretation=interpretation, date=date or timezone.now(),
        )

    def detail(self, diary):
        self.client.force_login(diary.user)
        return self.client.get(reverse('diary_detail', args=[diary.pk]))


class FindSimilarDiariesTests(SimilarDreamTestCase):
    def test_other_users_dreams_are_never_shown_even_with_score_one(self):
        other_interpretation = self.interpretation(user=self.other, vector=self.query)
        self.diary(other_interpretation)

        self.assertEqual(find_similar_diaries(self.user, self.query), [])

    def test_current_interpretation_is_excluded(self):
        current = self.interpretation(vector=self.query)
        self.diary(current)
        similar = self.interpretation(vector=self.query)
        similar_diary = self.diary(similar)

        self.assertEqual(find_similar_diaries(self.user, self.query, exclude=current.pk), [similar_diary])

    def test_interpretation_without_diary_or_with_deleted_diary_is_excluded(self):
        without_diary = self.interpretation(vector=self.query)
        deleted = self.interpretation(vector=self.query)
        self.diary(deleted).delete()

        self.assertEqual(find_similar_diaries(self.user, self.query), [])
        self.assertFalse(Diary.objects.filter(interpretation=without_diary).exists())

    def test_interpretations_without_diary_do_not_push_out_diaries(self):
        diary = self.diary(self.interpretation(vector=vec(0.8, 0.6, 0)))
        for _ in range(3):
            self.interpretation(vector=self.query)

        self.assertEqual(find_similar_diaries(self.user, self.query), [diary])

    @override_settings(SIMILAR_DREAM_SEARCH_LIMIT=1)
    def test_only_recent_dreams_within_limit_are_compared(self):
        now = timezone.now()
        self.diary(self.interpretation(vector=self.query, created=now - timedelta(days=2)))
        recent = self.diary(self.interpretation(vector=self.query, created=now - timedelta(days=1)))

        self.assertEqual(find_similar_diaries(self.user, self.query), [recent])

    def test_different_model_is_excluded(self):
        diary = self.diary(self.interpretation(vector=self.query, model='old-model'))

        self.assertNotIn(diary, find_similar_diaries(self.user, self.query))
        self.assertEqual(find_similar_diaries(self.user, self.query), [])

    def test_different_length_vector_is_skipped(self):
        self.diary(self.interpretation(vector=vec(1, 0)))
        kept = self.diary(self.interpretation(vector=vec(1, 0, 0)))

        self.assertEqual(find_similar_diaries(self.user, self.query), [kept])

    def test_below_threshold_is_excluded(self):
        self.diary(self.interpretation(vector=vec(0.3, 0.9539, 0)))

        self.assertEqual(find_similar_diaries(self.user, self.query), [])

    def test_sorted_by_score_then_newer_and_limited_to_three(self):
        base = timezone.now()
        best = self.diary(self.interpretation(vector=vec(1, 0, 0), created=base - timedelta(days=5)))
        older_tie = self.diary(self.interpretation(vector=vec(0.8, 0.6, 0), created=base - timedelta(days=4)))
        newer_tie = self.diary(self.interpretation(vector=vec(0.8, 0.6, 0), created=base - timedelta(days=3)))
        self.diary(self.interpretation(vector=vec(0.6, 0.8, 0), created=base - timedelta(days=2)))
        self.diary(self.interpretation(vector=vec(0.5, 0.866, 0), created=base - timedelta(days=1)))

        self.assertEqual(find_similar_diaries(self.user, self.query), [best, newer_tie, older_tie])

    def test_multiple_diaries_for_one_interpretation_show_latest_once(self):
        interpretation = self.interpretation(vector=vec(1, 0, 0))
        self.diary(interpretation, date=timezone.now() - timedelta(days=2))
        latest = self.diary(interpretation, date=timezone.now() - timedelta(days=1))
        self.diary(interpretation, date=timezone.now() - timedelta(days=3))

        self.assertEqual(find_similar_diaries(self.user, self.query), [latest])

    def test_zero_or_missing_query_returns_nothing(self):
        self.diary(self.interpretation(vector=self.query))

        self.assertEqual(find_similar_diaries(self.user, None), [])
        self.assertEqual(find_similar_diaries(self.user, vec(0, 0, 0)), [])


class SaveEmbeddingTests(SimilarDreamTestCase):
    def test_zero_or_missing_vector_is_not_saved(self):
        interpretation = self.interpretation()

        save_embedding(interpretation, None)
        save_embedding(interpretation, vec(0, 0, 0))

        self.assertFalse(DreamEmbedding.objects.exists())

    def test_vector_is_saved_as_little_endian_float32_with_model(self):
        interpretation = self.interpretation()

        save_embedding(interpretation, vec(0.5, -1, 2))

        saved = DreamEmbedding.objects.get(interpretation=interpretation)
        self.assertEqual(saved.model, MODEL)
        self.assertEqual(bytes(saved.vector), np.array([0.5, -1, 2], '<f4').tobytes())


class FindSimilarToDiaryTests(SimilarDreamTestCase):
    def test_detail_page_shows_only_own_similar_dreams(self):
        current = self.diary(self.interpretation(vector=self.query))
        own = self.diary(self.interpretation(vector=self.query))
        other = self.diary(self.interpretation(user=self.other, vector=self.query))

        self.assertEqual(find_similar_to_diary(current), [own])
        response = self.detail(current)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['similar_diaries'], [own])
        self.assertContains(response, own.get_absolute_url())
        self.assertNotContains(response, other.get_absolute_url())

    def test_diary_without_vector_gets_200_and_no_card(self):
        diary = self.diary(self.interpretation())
        self.diary(self.interpretation(vector=self.query))

        response = self.detail(diary)

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'similar-dream-link')

    def test_diary_with_old_model_vector_is_not_compared(self):
        diary = self.diary(self.interpretation(vector=self.query, model='old-model'))
        self.diary(self.interpretation(vector=self.query))

        self.assertEqual(find_similar_to_diary(diary), [])

    def test_diary_without_interpretation_gets_200(self):
        diary = Diary.objects.create(user=self.user, interpretation=None)

        response = self.detail(diary)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(find_similar_to_diary(diary), [])

    def test_similar_text_is_escaped(self):
        current = self.diary(self.interpretation(vector=self.query))
        self.diary(self.interpretation(vector=self.query, text='<script>alert(1)</script>'))

        response = self.detail(current)

        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertNotContains(response, '<script>alert(1)</script>')


class InterpretPageTests(SimilarDreamTestCase):
    def setUp(self):
        super().setUp()
        mock.patch.object(dreams, 'load_index').start()
        self.addCleanup(mock.patch.stopall)

    def interpret(self, vector, user=None):
        if user is not None:
            self.client.force_login(user)
        with mock.patch.object(ai, 'interpret_dream', return_value=answer_with(vector)):
            return self.client.post(reverse('dream_interpreter'), {'input_text': '꿈 내용'})

    def test_other_users_dreams_are_never_shown_on_result_page(self):
        other_diary = self.diary(self.interpretation(user=self.other, vector=self.query))

        response = self.interpret(self.query, user=self.user)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['similar_diaries'], [])
        self.assertNotContains(response, other_diary.get_absolute_url())

    def test_logged_in_result_shows_own_similar_dream_and_saves_it(self):
        own_diary = self.diary(self.interpretation(vector=self.query))

        response = self.interpret(self.query, user=self.user)

        self.assertEqual(response.context['similar_diaries'], [own_diary])
        self.assertContains(response, own_diary.get_absolute_url())
        saved = Interpretation.objects.get(pk=response.context['interpretation'].pk)
        self.assertEqual(saved.embedding.model, MODEL)

    def test_anonymous_result_saves_nothing_and_shows_nothing(self):
        self.diary(self.interpretation(vector=self.query))

        response = self.interpret(self.query)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context.get('similar_diaries'))
        self.assertNotContains(response, 'similar-dream-link')
        self.assertEqual(DreamEmbedding.objects.count(), 1)
        self.assertEqual(Interpretation.objects.count(), 1)

    def test_logged_in_result_saves_one_embedding_and_makes_one_embeddings_call(self):
        self.client.force_login(self.user)
        openai = mock.patch.object(ai, 'get_client').start().return_value
        openai.chat.completions.create.return_value = ai_reply(ANSWER)
        openai.embeddings.create.return_value = SimpleNamespace(
            data=[SimpleNamespace(embedding=[1.0, 0.0, 0.0])],
        )
        mock.patch.object(ai, 'load_categories', return_value=(['사람'], ['가족'])).start()
        mock.patch.object(ai, 'search_similar_dreams', return_value=[]).start()

        response = self.client.post(reverse('dream_interpreter'), {'input_text': '꿈 내용'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(openai.embeddings.create.call_count, 1)
        saved = DreamEmbedding.objects.get()
        self.assertEqual(saved.interpretation.user, self.user)
        self.assertEqual(bytes(saved.vector), np.array([1, 0, 0], '<f4').tobytes())
        self.assertNotIn('vector', response.context['answer'])


class AccountDeleteEmbeddingTests(SimilarDreamTestCase):
    def test_account_deletion_removes_embeddings(self):
        self.interpretation(vector=self.query)
        self.interpretation(user=self.other, vector=self.query)
        self.client.force_login(self.user)

        self.client.post(reverse('account_delete'), {'password': PASSWORD})

        self.assertEqual(list(DreamEmbedding.objects.values_list('interpretation__user', flat=True)),
                         [self.other.pk])
