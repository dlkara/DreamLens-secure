"""데모 해몽. 입력과 가장 비슷한 예시 데이터를 그대로 보여주며, OpenAI는 부르지 않는다."""
from ..dream_data import load_index, load_metadata
from .vectors import embed

MIN_SCORE = 0.15


class NoMatch(Exception):
    """기준 점수를 넘는 예시가 없을 때"""


def find_examples(text, count=5):
    query = embed([text])
    if not query.any():
        return []
    distances, indices = load_index().search(query, count)
    metadata = load_metadata()
    # 벡터가 단위 길이이므로 제곱 L2 거리 d에 대해 코사인 유사도는 1 - d / 2
    return [
        metadata[i] for distance, i in zip(distances[0], indices[0])
        if i >= 0 and 1 - float(distance) / 2 >= MIN_SCORE
    ]


def interpret_dream(dream):
    examples = find_examples(dream)
    if not examples:
        raise NoMatch
    best = examples[0]
    return {
        'main_category': best['대분류'],
        'sub_category': best['소분류'],
        'interpretation': best['답변'],
        'keywords': list(best['키워드']),
        'summary': best['요약'],
        'references': examples,
    }


def interpret_keywords(keywords):
    paragraphs = []
    matched = False
    for keyword in keywords:
        examples = find_examples(keyword, count=1)
        if examples:
            matched = True
            paragraphs.append(f"{keyword}: {examples[0]['해몽']}")
        else:
            paragraphs.append(f"{keyword}: 예시 데이터에 없는 키워드입니다.")
    if not matched:
        raise NoMatch
    return {
        'interpretation': "\n\n".join(paragraphs),
        'summary': f"{', '.join(keywords)} 키워드별 예시 해몽을 이어 붙인 예시입니다.",
    }


def example_texts(count=5):
    """대분류가 겹치지 않도록 앞에서부터 고른 예문"""
    seen, texts = set(), []
    for item in load_metadata():
        if item['대분류'] not in seen:
            seen.add(item['대분류'])
            texts.append(item['예문'])
        if len(texts) == count:
            break
    return texts
