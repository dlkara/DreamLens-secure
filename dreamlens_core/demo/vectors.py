"""데모용 벡터. 외부 임베딩 대신 낱말과 글자 2·3개 조각을 해시해 벡터를 만든다."""
import re
import zlib
from pathlib import Path

import faiss
import numpy as np

DATA_PATH = Path(__file__).with_name('dreams.json')
DIMENSION = 32768
WORD_WEIGHT = 3
NON_WORD = re.compile(r'\W')
PARTICLE = re.compile(r'(?<=.)(에서|에게|한테|께서|으로|이랑|은|는|이|가|을|를|에|의|도|로|와|과|랑)$')
# 어느 꿈에나 나올 수 있어 비교에 도움이 되지 않는 말
COMMON_WORDS = {'꿈', '이', '그', '저', '제', '내', '나', '안', '위', '한', '다', '더', '잘', '곳', '사람'}


def _features(token):
    word = NON_WORD.sub('', token)
    stem = PARTICLE.sub('', word)
    if not stem or stem in COMMON_WORDS:
        return
    # 낱말이 통째로 같으면 글자 조각만 겹칠 때보다 더 비슷하게 본다. '용을'은 조사를 뗀 '용'으로 비교한다.
    yield f'={stem}', WORD_WEIGHT
    for size in (2, 3):
        for start in range(len(word) - size + 1):
            yield word[start:start + size], 1


def embed(texts):
    vectors = np.zeros((len(texts), DIMENSION), dtype='float32')
    for row, text in enumerate(texts):
        for token in text.split():
            for feature, weight in _features(token):
                vectors[row, zlib.crc32(feature.encode('utf-8')) % DIMENSION] = weight
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.where(norms == 0, 1, norms)


def build_index(items):
    vectors = embed([f"{item['꿈']} {' '.join(item['검색어'])}" for item in items])
    index = faiss.IndexFlatL2(DIMENSION)
    index.add(vectors)
    return index
