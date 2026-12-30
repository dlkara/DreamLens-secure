from collections import Counter, defaultdict

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from ..models import Diary
from ..months import Month

FIRST_YEAR = 2023


def split_keywords(diary):
    keywords = diary.interpretation.keywords if diary.interpretation else None
    return [word.strip() for word in (keywords or '').split(',') if word.strip()]


def top_keywords_by_emotion(diaries):
    counters = defaultdict(Counter)
    for diary in diaries:
        if diary.emotion:
            counters[str(diary.emotion)].update(split_keywords(diary))
    return {
        emotion: [keyword for keyword, _ in counter.most_common(3)]
        for emotion, counter in sorted(counters.items()) if counter
    }


@login_required
def report_base(request):
    return redirect('report', yyyymm=Month.current().yyyymm)


@login_required
def report(request, yyyymm):
    month = Month.from_url(yyyymm)
    diaries = month.filter(Diary.objects.filter(user=request.user))
    diaries = list(diaries.select_related('emotion', 'dream_type', 'interpretation'))

    dream_types = Counter(str(diary.dream_type or '미분류') for diary in diaries)
    emotions = Counter(str(diary.emotion or '💭 기록 없음') for diary in diaries)
    keywords = Counter(keyword for diary in diaries for keyword in split_keywords(diary))

    current = Month.current()
    return render(request, 'report.html', {
        'month': month,
        'current': current,
        'first_month': Month(FIRST_YEAR, 1),
        'years': range(FIRST_YEAR, current.year + 1),
        'months': range(1, 13),
        'has_data': bool(diaries),
        'chart_data': {
            'dreamTypes': dream_types.most_common(),
            'emotions': emotions.most_common(),
            'keywords': keywords.most_common(),
        },
        'emotion_keywords': top_keywords_by_emotion(diaries),
    })
