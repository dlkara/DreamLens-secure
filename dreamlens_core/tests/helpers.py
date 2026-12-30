import json
from types import SimpleNamespace

ANSWER = {
    'main_category': '사람', 'sub_category': '가족', 'interpretation': '해몽 결과',
    'keywords': ['돈', '집', '물'], 'summary': '요약',
}

PASSWORD = 'dream-Pass-91'


def ai_reply(content, finish_reason='stop'):
    """OpenAI 응답 객체 흉내. dict는 JSON 문자열로 바꾼다."""
    if isinstance(content, dict):
        content = json.dumps(content, ensure_ascii=False)
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content), finish_reason=finish_reason)]
    )
