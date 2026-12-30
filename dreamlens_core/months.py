from datetime import datetime
from typing import NamedTuple

from django.http import Http404
from django.utils import timezone

from .forms import MIN_DIARY_YEAR

MAX_YEAR = 2100


class Month(NamedTuple):
    """주소에서 202601처럼 쓰는 연·월"""
    year: int
    month: int

    @classmethod
    def from_url(cls, yyyymm):
        year, month = divmod(yyyymm, 100)
        if not (MIN_DIARY_YEAR <= year <= MAX_YEAR and 1 <= month <= 12):
            raise Http404
        return cls(year, month)

    @classmethod
    def current(cls):
        today = timezone.localdate()
        return cls(today.year, today.month)

    @property
    def yyyymm(self):
        return self.year * 100 + self.month

    @property
    def previous(self):
        return Month(self.year - 1, 12) if self.month == 1 else Month(self.year, self.month - 1)

    @property
    def next(self):
        return Month(self.year + 1, 1) if self.month == 12 else Month(self.year, self.month + 1)

    @property
    def start(self):
        return timezone.make_aware(datetime(self.year, self.month, 1))

    def filter(self, diaries):
        return diaries.filter(date__gte=self.start, date__lt=self.next.start)
