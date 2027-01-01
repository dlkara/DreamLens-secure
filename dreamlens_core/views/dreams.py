import logging

from django.conf import settings
from django.db import transaction
from django.shortcuts import render

from .. import ai, similar_dreams
from ..demo.answers import NoMatch, example_texts
from ..dream_data import DreamDataError, load_dictionary, load_index
from ..models import Interpretation
from ..rate_limits import check_ai_limit

logger = logging.getLogger(__name__)


def ai_limit_response(request, template, context, retry_after):
    context['error'] = "AI 이용 한도를 초과했습니다. 잠시 후 다시 시도해주세요."
    response = render(request, template, context, status=429)
    response['Retry-After'] = str(retry_after)
    return response


def ai_error_response(request, template, context):
    """자세한 원인은 화면 대신 로그에만 남긴다."""
    logger.exception("AI 호출 실패")
    context['error'] = "AI가 답변을 생성하는 데 실패했습니다. 잠시 후 다시 시도해주세요."
    return render(request, template, context, status=503)


def dream_interpreter(request):
    template = 'dream/interpret.html'
    context = {'max_length': settings.AI_DREAM_MAX_LENGTH}
    if settings.DEMO_MODE:
        context['demo_examples'] = example_texts()

    if request.method != 'POST':
        # 로그인하고 돌아왔을 때 입력했던 꿈을 다시 보여준다.
        context['dream'] = request.session.pop('saved_dream', '')
        return render(request, template, context)

    # 브라우저는 줄바꿈을 \r\n으로 보내므로, 화면의 글자 수와 맞도록 \n으로 통일한다.
    dream = request.POST.get('input_text', '').replace('\r\n', '\n').strip()
    context['dream'] = dream

    if len(dream) > settings.AI_DREAM_MAX_LENGTH:
        context['error'] = f"꿈 내용은 {settings.AI_DREAM_MAX_LENGTH}자 이내로 입력해주세요."
        return render(request, template, context, status=400)

    if not request.user.is_authenticated:
        request.session['saved_dream'] = dream

    if not dream:
        context['error'] = "꿈 내용을 입력해주세요."
        return render(request, template, context)

    try:
        load_index()
    except DreamDataError:
        logger.exception("해몽 데이터를 불러오지 못함")
        context['error'] = "해몽 데이터베이스를 불러올 수 없습니다. 관리자에게 문의하세요."
        return render(request, template, context, status=503)

    # 데모는 OpenAI를 부르지 않으므로 횟수를 세지 않는다.
    retry_after = 0 if settings.DEMO_MODE else check_ai_limit(request)
    if retry_after:
        return ai_limit_response(request, template, context, retry_after)

    try:
        answer = ai.interpret_dream(dream)
    except NoMatch:
        context['error'] = "예시 데이터에 없는 꿈입니다. 위 예시를 눌러보세요."
        return render(request, template, context)
    except ai.AIError:
        return ai_error_response(request, template, context)

    # 벡터는 화면에 보여주지 않고 비슷한 꿈을 찾는 데만 쓴다.
    vector = answer.pop('vector', None)
    context['answer'] = answer
    if request.user.is_authenticated:
        with transaction.atomic():
            interpretation = Interpretation.objects.create(
                user=request.user, input_text=dream, result=answer['interpretation'],
                keywords=answer['keywords'], summary=answer['summary'],
            )
            similar_dreams.save_embedding(interpretation, vector)
        context['interpretation'] = interpretation
        context['similar_diaries'] = similar_dreams.find_similar_diaries(
            request.user, vector, exclude=interpretation.pk,
        )
    return render(request, template, context)


def dream_combiner(request):
    template = 'dream/combine.html'
    values = [request.POST.get(name, '').strip() for name in ('kw1', 'kw2', 'kw3')]
    context = {'values': values, 'max_length': settings.AI_KEYWORD_MAX_LENGTH}

    keywords = [value for value in values if value]
    if not keywords:
        return render(request, template, context)

    if any(len(keyword) > settings.AI_KEYWORD_MAX_LENGTH for keyword in keywords):
        context['error'] = f"키워드는 {settings.AI_KEYWORD_MAX_LENGTH}자 이내로 입력해주세요."
        return render(request, template, context, status=400)

    retry_after = 0 if settings.DEMO_MODE else check_ai_limit(request)
    if retry_after:
        return ai_limit_response(request, template, context, retry_after)

    try:
        context['answer'] = ai.interpret_keywords(keywords)
    except NoMatch:
        context['error'] = "예시 데이터에 없는 키워드입니다. 용, 돼지, 바다 같은 키워드를 넣어보세요."
        return render(request, template, context)
    except ai.AIError:
        return ai_error_response(request, template, context)
    return render(request, template, context)


def dream_dict(request):
    try:
        dictionary = load_dictionary()
    except DreamDataError:
        logger.exception("꿈 사전 데이터를 불러오지 못함")
        return render(request, 'dream/dict.html', {
            'error': "꿈 사전 데이터를 불러올 수 없습니다. 잠시 후 다시 시도해주세요.",
        }, status=503)

    category = request.GET.get('category', '')
    subcategories = dictionary.get(category, {})
    subcategory = request.GET.get('subcategory', '')

    return render(request, 'dream/dict.html', {
        'categories': sorted(dictionary),
        'subcategories': list(subcategories),
        'category': category,
        'subcategory': subcategory,
        'dreams': subcategories.get(subcategory),
    })
