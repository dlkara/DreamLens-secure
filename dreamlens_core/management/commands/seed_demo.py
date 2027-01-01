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

DEMO_USERNAME = 'demo'
DEMO_PASSWORD = 'dream-demo-1234'
PREVIOUS_MONTH_COUNT = 10
CURRENT_MONTH_OFFSETS = (0, 2, 4, 6)  # 오늘부터 며칠 전 기록을 만들지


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
        days = self.previous_month_days(today) + [
            today - timedelta(days=offset) for offset in CURRENT_MONTH_OFFSETS
            if (today - timedelta(days=offset)).month == today.month
        ]
        if len(items) < len(days):
            raise CommandError("예시 데이터가 부족합니다.")

        # 항목이 고루 섞이도록 간격을 두고 고른다.
        picked = [items[i * len(items) // len(days)] for i in range(len(days))]
        for day, item in zip(days, picked):
            interpretation = Interpretation.objects.create(
                user=user, input_text=item['예문'], result=item['답변'],
                keywords=ai.format_keywords(item['키워드']), summary=item['요약'],
            )
            Diary.objects.create(
                user=user, interpretation=interpretation,
                emotion=Emotion.objects.get(name=item['감정']),
                dream_type=DreamType.objects.get(type=item['꿈종류']),
                date=min(timezone.make_aware(datetime.combine(day, time(21, 0))), now),
            )
        return len(days)

    def previous_month_days(self, today):
        first = today.replace(day=1) - timedelta(days=1)
        first = first.replace(day=1)
        last_day = calendar.monthrange(first.year, first.month)[1]
        return [first.replace(day=round(last_day * k / (PREVIOUS_MONTH_COUNT + 1)))
                for k in range(1, PREVIOUS_MONTH_COUNT + 1)]
