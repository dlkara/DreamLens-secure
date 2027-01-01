import calendar
from collections import defaultdict

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from ..forms import DiaryForm
from ..models import Diary, Interpretation
from ..months import Month
from ..similar_dreams import find_similar_to_diary
from .pages import alert_page

TITLE_LENGTH = 20


def get_own(model, request, pk):
    """본인의 기록만 반환한다. 다른 사람의 것인지 없는 것인지는 구분해서 알려주지 않는다."""
    try:
        return model.objects.get(pk=pk, user=request.user)
    except (model.DoesNotExist, ValueError):
        return None


def diary_not_found(request):
    return alert_page(request, "존재하지 않는 일기입니다.", status=404)


@login_required
def diary_list(request, yyyymm=None):
    if yyyymm is None:
        return redirect('diary_list', yyyymm=Month.current().yyyymm)

    month = Month.from_url(yyyymm)
    diaries = month.filter(Diary.objects.filter(user=request.user))

    colors = {}
    entries_by_day = defaultdict(list)
    for diary in diaries.select_related('dream_type', 'emotion', 'interpretation').order_by('pk'):
        day = timezone.localtime(diary.date).day
        dream_type = diary.dream_type.type if diary.dream_type else ''
        # 하루에 여러 개를 썼으면 먼저 쓴 일기의 색을 쓴다.
        colors.setdefault(day, dream_type if dream_type in ('good', 'bad') else 'normal')

        text = diary.interpretation.input_text if diary.interpretation else ''
        entries_by_day[day].append({
            'pk': diary.pk,
            'title': text[:TITLE_LENGTH] + ('…' if len(text) > TITLE_LENGTH else ''),
            'dream_type': str(diary.dream_type or '미분류'),
            'icon': diary.emotion.icon if diary.emotion else '💭',
        })

    weeks = calendar.Calendar(firstweekday=calendar.SUNDAY).monthdayscalendar(*month)
    return render(request, 'diary/list.html', {
        'month': month,
        'today': timezone.localdate().day if month == Month.current() else None,
        'weeks': [[{'day': day, 'color': colors.get(day, '')} for day in week] for week in weeks],
        'entries_by_day': entries_by_day,
    })


@login_required
def diary_detail(request, pk):
    diary = get_own(Diary, request, pk)
    if diary is None:
        return diary_not_found(request)
    return render(request, 'diary/detail.html', {
        'diary': diary,
        'similar_diaries': find_similar_to_diary(diary),
    })


@login_required
def diary_write(request, save=False):
    """해몽 결과 화면에서 넘어오면 작성 화면을 보여주고, 작성 화면에서 넘어오면(save) 저장한다."""
    if request.method != 'POST':
        return alert_page(request, "올바르지 않은 접근입니다.")

    interpretation = get_own(Interpretation, request, request.POST.get('interpret_pk'))
    if interpretation is None:
        return alert_page(request, "존재하지 않는 해몽입니다.", status=404)

    form = DiaryForm(request.POST if save else None)
    if form.is_valid():
        diary = form.save(commit=False)
        diary.user = request.user
        diary.interpretation = interpretation
        diary.save()
        return alert_page(request, "작성 완료되었습니다!", url=diary)
    return render(request, 'diary/write.html', {'interpretation': interpretation, 'form': form})


@login_required
def diary_update(request, pk):
    diary = get_own(Diary, request, pk)
    if diary is None:
        return diary_not_found(request)

    form = DiaryForm(request.POST if request.method == 'POST' else None, instance=diary)
    if form.is_valid():
        form.save()
        return alert_page(request, "수정 성공", url=diary)
    return render(request, 'diary/update.html', {'form': form, 'diary': diary})


@login_required
def diary_delete(request):
    if request.method != 'POST':
        return alert_page(request, "올바르지 않은 접근입니다.")

    diary = get_own(Diary, request, request.POST.get('pk'))
    if diary is None:
        return alert_page(request, "삭제 실패")
    diary.delete()
    return alert_page(request, "삭제 성공", url='diary_list_base')
