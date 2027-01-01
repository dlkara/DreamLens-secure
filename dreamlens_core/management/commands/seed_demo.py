import calendar
import json
from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from dreamlens_core import ai
from dreamlens_core.demo.vectors import DATA_PATH
from dreamlens_core.models import Diary, DreamType, Emotion, Interpretation, User
from dreamlens_core.similar_dreams import save_embedding

DEMO_USERNAME = 'demo'
DEMO_PASSWORD = 'dream-demo-1234'
PREVIOUS_MONTH_COUNT = 10
CURRENT_MONTH_OFFSETS = (0, 2, 4, 6)  # 오늘부터 며칠 전 기록을 만들지
PREVIOUS_MONTH_ITEMS = (0, 2, 4, 6, 8, 10, 12)  # 지난달 일기로 쓸 예문 번호
CURRENT_MONTH_ITEMS = (14, 16, 18, 20)  # 이번 달 일기로 쓸 예문 번호
# 소분류의 예시 답변을 그대로 쓰고 문장만 바꾼 일기. 예시 꿈과 비슷한 꿈을 보여주기 위한 것이다.
SIMILAR_VARIANTS = (
    ('용', '작은 용이 구름을 뚫고 하늘로 올라가는 모습을 봤어요.'),
    ('뱀', '거실 바닥에서 뱀이 스르륵 기어가는 걸 봤어요.'),
    ('할머니', '오랜만에 뵌 할머니가 따뜻한 밥을 차려 주셨어요.'),
)


class Command(BaseCommand):
    help = "데모 계정과 예시 꿈 일기를 만든다. --settings=dreamlens_project.demo_settings 로 실행한다."

    def handle(self, *args, **options):
        if not settings.DEMO_MODE:
            raise CommandError("데모 설정에서만 실행할 수 있습니다: --settings=dreamlens_project.demo_settings")

        call_command('migrate', verbosity=0)

        user, _ = User.objects.get_or_create(username=DEMO_USERNAME, defaults={'nickname': '데모'})
        user.set_password(DEMO_PASSWORD)
        user.save()

        if user.diaries.exists():
            self.stdout.write("이미 일기가 있어 예시 일기를 만들지 않았습니다.")
        else:
            with transaction.atomic():
                count = self.create_diaries(user)
            self.stdout.write(f"예시 일기 {count}개를 만들었습니다.")

        self.stdout.write(f"데모 계정: {DEMO_USERNAME} / {DEMO_PASSWORD}")
        self.stdout.write("다음 명령: python manage.py runserver --settings=dreamlens_project.demo_settings")

    def create_diaries(self, user):
        try:
            items = json.loads(DATA_PATH.read_text(encoding='utf-8'))
        except (OSError, ValueError) as e:
            raise CommandError(f"{DATA_PATH}를 읽을 수 없습니다: {e}")

        today = timezone.localdate()
        now = timezone.now()
        current_days = [
            today - timedelta(days=offset) for offset in CURRENT_MONTH_OFFSETS
            if (today - timedelta(days=offset)).month == today.month
        ]
        if len(items) <= max(PREVIOUS_MONTH_ITEMS + CURRENT_MONTH_ITEMS):
            raise CommandError("예시 데이터가 부족합니다.")

        # (예시 항목, 일기에 쓸 문장) 순서로 지난달 일기를 먼저, 이번 달 일기를 나중에 만든다.
        entries = [(items[i], items[i]['예문']) for i in PREVIOUS_MONTH_ITEMS]
        entries += [(self.find_item(items, name), text) for name, text in SIMILAR_VARIANTS]
        entries += [(items[i], items[i]['예문']) for i in CURRENT_MONTH_ITEMS[:len(current_days)]]
        days = self.previous_month_days(today) + current_days

        for day, (item, text) in zip(days, entries):
            interpretation = Interpretation.objects.create(
                user=user, input_text=text, result=item['답변'],
                keywords=ai.format_keywords(item['키워드']), summary=item['요약'],
            )
            Diary.objects.create(
                user=user, interpretation=interpretation,
                emotion=Emotion.objects.get(name=item['감정']),
                dream_type=DreamType.objects.get(type=item['꿈종류']),
                date=min(timezone.make_aware(datetime.combine(day, time(21, 0))), now),
            )
            save_embedding(interpretation, ai.embed([text])[0])
        return len(entries)

    def find_item(self, items, subcategory):
        for item in items:
            if item['소분류'] == subcategory:
                return item
        raise CommandError(f"예시 데이터에 '{subcategory}' 소분류가 없습니다.")

    def previous_month_days(self, today):
        first = today.replace(day=1) - timedelta(days=1)
        first = first.replace(day=1)
        last_day = calendar.monthrange(first.year, first.month)[1]
        return [first.replace(day=round(last_day * k / (PREVIOUS_MONTH_COUNT + 1)))
                for k in range(1, PREVIOUS_MONTH_COUNT + 1)]
