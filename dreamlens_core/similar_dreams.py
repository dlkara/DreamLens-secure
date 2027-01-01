"""내 일기 속 비슷한 꿈 찾기. 저장해 둔 벡터끼리 코사인 유사도로 비교한다. OpenAI는 부르지 않는다."""
import numpy as np
from django.conf import settings
from django.db.models import Exists, OuterRef

from .models import Diary, DreamEmbedding, Interpretation

# 저장 형식. 바이트 순서와 자료형을 고정해 어느 서버에서 읽어도 같은 값이 된다.
VECTOR_DTYPE = '<f4'


def _has_signal(vector):
    """벡터가 없거나 전부 0이면 비교할 수 없다."""
    return vector is not None and bool(np.any(vector))


def _decode(blob):
    return np.frombuffer(bytes(blob), dtype=VECTOR_DTYPE)


def save_embedding(interpretation, vector):
    if not _has_signal(vector):
        return
    DreamEmbedding.objects.create(
        interpretation=interpretation,
        model=settings.AI_EMBEDDING_MODEL,
        vector=np.asarray(vector, dtype=VECTOR_DTYPE).tobytes(),
    )


def find_similar_diaries(user, vector, exclude=None, count=3):
    if not _has_signal(vector):
        return []
    query = np.asarray(vector, dtype=VECTOR_DTYPE)

    # 1단계: 벡터 없이 순서대로 해몽 pk만 고른다. 큰 blob을 정렬하면 MySQL 정렬 메모리가 부족해진다.
    candidates = Interpretation.objects.filter(
        user=user,
        embedding__model=settings.AI_EMBEDDING_MODEL,
    ).filter(
        Exists(Diary.objects.filter(user=user, interpretation=OuterRef('pk'))),
    )
    if exclude is not None:
        candidates = candidates.exclude(pk=exclude)
    # MySQL은 IN 부분 쿼리에서 LIMIT을 지원하지 않으므로 pk 목록을 먼저 읽는다.
    pks = list(
        candidates.order_by('-created_at', '-pk')
        .values_list('pk', flat=True)[:settings.SIMILAR_DREAM_SEARCH_LIMIT]
    )
    if not pks:
        return []
    newer_rank = {pk: rank for rank, pk in enumerate(pks)}

    # 2단계: 고른 pk의 벡터만 읽는다. 정렬하지 않으므로 ORDER BY가 없다.
    rows = DreamEmbedding.objects.filter(
        interpretation_id__in=pks, model=settings.AI_EMBEDDING_MODEL,
    ).values_list('interpretation_id', 'vector')

    query_norm = np.linalg.norm(query)
    scored = []
    for interpretation_id, blob in rows:
        stored = _decode(blob)
        # 다른 길이의 벡터는 비교할 수 없으므로 건너뛴다.
        if stored.shape != query.shape:
            continue
        stored_norm = np.linalg.norm(stored)
        if stored_norm == 0:
            continue
        score = float(np.dot(query, stored) / (query_norm * stored_norm))
        if score >= settings.SIMILAR_DREAM_MIN_SCORE:
            scored.append((score, interpretation_id))

    # 점수가 같으면 최근 해몽을 먼저 보여준다.
    ranked = sorted(scored, key=lambda item: (-item[0], newer_rank[item[1]]))[:count]
    if not ranked:
        return []
    ids = [interpretation_id for _, interpretation_id in ranked]

    # 해몽 하나에 일기가 여럿이면 가장 최근 일기만 쓴다.
    latest = {}
    diaries = Diary.objects.filter(user=user, interpretation_id__in=ids).select_related(
        'interpretation', 'emotion', 'dream_type',
    ).order_by('-date', '-pk')
    for diary in diaries:
        latest.setdefault(diary.interpretation_id, diary)
    return [latest[interpretation_id] for interpretation_id in ids if interpretation_id in latest]


def find_similar_to_diary(diary):
    interpretation = diary.interpretation
    if interpretation is None:
        return []
    embedding = DreamEmbedding.objects.filter(
        interpretation=interpretation, model=settings.AI_EMBEDDING_MODEL,
    ).first()
    if embedding is None:
        return []
    return find_similar_diaries(
        diary.user, _decode(embedding.vector), exclude=interpretation.pk,
    )
