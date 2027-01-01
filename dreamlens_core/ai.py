"""OpenAI 호출. 실패 원인과 관계없이 AIError 하나만 밖으로 내보낸다."""
import json
from contextlib import contextmanager
from functools import lru_cache

import numpy as np
from django.conf import settings
from openai import OpenAI, OpenAIError

from .demo import answers as demo_answers
from .demo.vectors import embed as demo_embed
from .dream_data import clean_text, load_categories, search_similar_dreams

TEXT = {"type": "string"}


class AIError(Exception):
    """OpenAI 호출에 실패했거나 답변이 약속한 형식이 아닐 때"""


@contextmanager
def _wrap_openai_errors():
    try:
        yield
    except OpenAIError as e:
        raise AIError("OpenAI 호출 실패") from e


@lru_cache(maxsize=1)
def get_client():
    # 라이브러리 기본값(10분, 재시도 2회)은 응답이 없을 때 서버를 너무 오래 붙잡는다.
    return OpenAI(api_key=settings.OPENAI_API_KEY, timeout=settings.AI_TIMEOUT, max_retries=1)


def embed(texts):
    if settings.DEMO_MODE:
        return demo_embed(texts)
    with _wrap_openai_errors():
        response = get_client().embeddings.create(input=texts, model=settings.AI_EMBEDDING_MODEL)
    return np.array([item.embedding for item in response.data], dtype='float32')


def _ask(system, prompt, properties):
    """properties에 정의한 항목을 모두 채운 답변을 dict로 받는다."""
    with _wrap_openai_errors():
        response = get_client().chat.completions.create(
            model=settings.AI_MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            # 추론 과정이 출력 토큰 한도를 쓰지 않도록 끈다.
            reasoning_effort="none",
            max_completion_tokens=settings.AI_MAX_OUTPUT_TOKENS,
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "dream_answer",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": properties,
                        "required": list(properties),
                        "additionalProperties": False,
                    },
                },
            },
        )

    choice = response.choices[0]
    try:
        answer = json.loads(choice.message.content)
        answer = {key: answer[key] for key in properties}
    except (TypeError, ValueError, KeyError) as e:
        raise AIError(f"답변 형식 오류 (finish_reason={choice.finish_reason})") from e

    if not answer['interpretation'].strip():
        raise AIError("해몽 내용이 비어 있음")
    return {key: value.strip() if isinstance(value, str) else value for key, value in answer.items()}


def format_keywords(keywords):
    """최대 3개를 쉼표로 잇는다. 3 * 30자 + 구분자 < Interpretation.keywords의 100자"""
    words = [word.strip()[:30] for word in ','.join(keywords).split(',')]
    return ', '.join([word for word in words if word][:3])


def format_references(items):
    """화면과 프롬프트에 함께 쓰는 참고 꿈 목록. 분류가 없는 데이터도 있다."""
    return [
        {
            'category': clean_text(item.get('대분류', '')),
            'subcategory': clean_text(item.get('소분류', '')),
            'dream': clean_text(item.get('꿈', '')),
            'interpretation': clean_text(item.get('해몽', '')),
        }
        for item in items
    ]


def interpret_dream(dream):
    if settings.DEMO_MODE:
        answer = demo_answers.interpret_dream(dream)
        answer['keywords'] = format_keywords(answer['keywords'])
        answer['references'] = format_references(answer['references'])
        answer['vector'] = demo_embed([dream])[0]
        return answer

    # 임베딩은 이 한 번만 부른다. 참고 꿈 검색과 비슷한 꿈 저장에 같은 벡터를 쓴다.
    vectors = embed([dream])
    references = format_references(search_similar_dreams(vectors))
    reference_text = "\n\n".join(
        f"{number}. 꿈: {item['dream']}\n   해몽: {item['interpretation']}"
        for number, item in enumerate(references, 1)
    )
    main_categories, sub_categories = load_categories()

    prompt = f"""
당신은 꿈 해몽과 분류에 매우 능숙한 AI 전문가입니다. 당신의 임무는 아래 정보를 바탕으로 사용자의 꿈을 분석하는 것입니다.

---
[분류 기준 정보]
- 가능한 대분류: {main_categories}
- 가능한 소분류: {sub_categories}

[해몽 참고 정보]
- 유사한 꿈 데이터베이스:
{reference_text}
---
[사용자 꿈 이야기]:
{dream}
---
[작업 지침]:
각 항목에는 제목이나 번호 없이 내용만 작성하세요.
"""
    answer = _ask(
        "당신은 꿈을 분석하고, 분류하고, 해몽하고, 요약하는 다재다능한 AI 전문가입니다.",
        prompt,
        {
            "main_category": {
                **TEXT, "description": "[분류 기준 정보]에서 고른 대분류. 일치하는 것이 없으면 '해당 없음'",
            },
            "sub_category": {
                **TEXT, "description": "[분류 기준 정보]에서 고른 소분류. 일치하는 것이 없으면 '해당 없음'",
            },
            "interpretation": {
                **TEXT,
                "description": "'사용자님의 꿈을 자세히 살펴보니...'와 같이 친근한 말투로 시작하는 상세한 해몽과 따뜻한 조언",
            },
            "keywords": {
                "type": "array", "items": TEXT, "description": "꿈의 의미를 압축하는 핵심 명사 키워드 3개",
            },
            "summary": {**TEXT, "description": "상세 해몽의 내용을 요약한 세 개의 문장"},
        },
    )
    answer['keywords'] = format_keywords(answer['keywords'])
    answer['references'] = references
    answer['vector'] = vectors[0]
    return answer


def interpret_keywords(keywords):
    if settings.DEMO_MODE:
        return demo_answers.interpret_keywords(keywords)

    prompt = f"""
당신은 한국의 전통 해몽 전문가이자 현대 심리학 상담가입니다.
전통적 상징 해석과 함께, 사용자의 심리 상태와 현실적인 맥락도 고려해 해몽을 분석합니다.
당신의 임무는 사용자가 제시한 다음 [키워드 조합]이 꿈에서 함께 나타났을 때 가질 수 있는 상징적 의미를
한국 문화적 맥락에 맞춰 깊이 있게 분석하고 설명하는 것입니다.
또한 당신의 목표는 사용자가 제시한 키워드들이 조합된 꿈이
심리적으로 어떤 의미를 가질 수 있는지 통합적으로 설명하는 것입니다.

[키워드 조합]:
{", ".join(keywords)}

[분석 지침]:
1. 각 키워드가 꿈에서 보편적으로 가지는 상징적 의미를 설명해주세요.
2. 특히 한국 문화권에서 해당 키워드들이 가지는 전통적인 해석(길몽/흉몽 등)을 우선적으로 고려해주세요.
   예: 돼지꿈 = 재물, 까마귀꿈 = 불길함, 용꿈 = 태몽/성공
3. 키워드 간의 조합이 가지는 복합적인 의미도 함께 분석해주세요.
4. 전통적인 상징으로 보기 어려운 키워드가 포함된 경우, 솔직하게 "최근의 관심사나 개인적인 경험이 반영된 것일 수 있다"고 안내해주세요.
5. 해몽과 요약에는 제목 없이 내용만 작성해주세요.

[예외 지침]:
- 키워드가 전통적 해몽에서 의미가 약한 경우, “이 키워드는 전통 해석보다는 사용자의 최근 관심사나 경험이 반영된 것일 수 있습니다.”라고 명확히 안내하세요.

[톤]:
- 따뜻하고 신뢰감 있는 말투
- 너무 단정적이기보다 조심스럽고 공감 가는 어조
- 이모티콘/줄임말/구어체는 사용하지 마세요.
"""
    return _ask("당신은 숙련된 꿈 해몽가입니다.", prompt, {
        "interpretation": {**TEXT, "description": "해몽 내용"},
        "summary": {**TEXT, "description": "해몽을 2~3문장으로 요약한 내용"},
    })
