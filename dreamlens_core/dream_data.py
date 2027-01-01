"""
꿈 사전 데이터와 유사 꿈 검색 색인.
처음 쓸 때 한 번만 읽으므로, 데이터를 바꾸면 서버를 다시 시작해야 한다.
"""
import json
from functools import lru_cache

import faiss
from django.conf import settings

from .demo.vectors import DATA_PATH as DEMO_DATA_PATH, build_index as build_demo_index

SOURCE_PATH = settings.BASE_DIR / 'data' / 'dream.json'
METADATA_PATH = settings.BASE_DIR / 'data' / 'meta_dream.json'
INDEX_PATH = settings.BASE_DIR / 'vectorDB' / 'dream.index'


class DreamDataError(Exception):
    """데이터 파일이 없거나 읽을 수 없을 때"""


def clean_text(text):
    return text.strip().strip('"')


@lru_cache(maxsize=1)
def load_metadata():
    path = DEMO_DATA_PATH if settings.DEMO_MODE else METADATA_PATH
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        raise DreamDataError(f"{path.name}을 읽을 수 없음") from e


@lru_cache(maxsize=1)
def load_index():
    if settings.DEMO_MODE:
        return build_demo_index(load_metadata())
    try:
        index = faiss.read_index(str(INDEX_PATH))
    except RuntimeError as e:
        raise DreamDataError(f"{INDEX_PATH.name}를 읽을 수 없음") from e
    if index.ntotal > len(load_metadata()):
        raise DreamDataError("검색 색인과 꿈 데이터의 개수가 맞지 않음")
    return index


@lru_cache(maxsize=1)
def load_dictionary():
    """{대분류: {소분류: [꿈, ...]}}"""
    dictionary = {}
    for item in load_metadata():
        subcategories = dictionary.setdefault(clean_text(item.get('대분류', '')), {})
        subcategories.setdefault(clean_text(item.get('소분류', '')), []).append(item)
    return dictionary


def load_categories():
    dictionary = load_dictionary()
    return sorted(dictionary), sorted({sub for subs in dictionary.values() for sub in subs})


def search_similar_dreams(vector, count=5):
    _, indices = load_index().search(vector, count)
    metadata = load_metadata()
    # 저장된 꿈이 count개보다 적으면 faiss가 빈 자리를 -1로 채운다.
    return [metadata[i] for i in indices[0] if i >= 0]
