from django.contrib.auth.models import AbstractUser
from django.db import models
from django.urls import reverse
from django.utils import timezone


class User(AbstractUser):
    # 기본 User 모델과 역참조 이름이 겹치지 않도록 다시 정의한다.
    groups = models.ManyToManyField(
        'auth.Group',
        related_name='dreamlens_user_groups',
        blank=True,
        help_text='The groups this user belongs to. A user will get all permissions granted to each of their groups.',
        verbose_name='groups',
    )
    user_permissions = models.ManyToManyField(
        'auth.Permission',
        related_name='dreamlens_user_permissions',
        blank=True,
        help_text='Specific permissions for this user.',
        verbose_name='user permissions',
    )

    nickname = models.CharField(max_length=50, unique=False)
    birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, null=True, blank=True)
    provider = models.CharField(max_length=200, null=True, blank=True)
    provider_id = models.CharField(max_length=200, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Interpretation(models.Model):
    """AI가 생성한 해몽 결과"""
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    input_text = models.TextField(blank=True)
    result = models.TextField()
    keywords = models.CharField(max_length=100, null=True, blank=True)
    summary = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user}님의 해몽 (ID: {self.pk})"


class DreamEmbedding(models.Model):
    """해몽한 꿈을 비교용 숫자(벡터)로 바꾼 값. float32 little-endian 바이트로 저장한다."""
    interpretation = models.OneToOneField(Interpretation, on_delete=models.CASCADE, related_name='embedding')
    model = models.CharField(max_length=100)
    vector = models.BinaryField()

    def __str__(self):
        return f"해몽 {self.interpretation_id}의 임베딩 ({self.model})"


class Emotion(models.Model):
    """꿈을 꿀 때 느낀 감정"""
    icon = models.CharField(max_length=50, unique=True, verbose_name="이모티콘")
    name = models.CharField(max_length=50, unique=True, verbose_name="감정")

    class Meta:
        verbose_name = "감정"
        verbose_name_plural = "감정 목록"

    def __str__(self):
        return f"{self.icon} {self.name}"


class DreamType(models.Model):
    LABELS = {'good': '길몽', 'bad': '흉몽', 'normal': '일반몽'}

    type = models.CharField(max_length=50, unique=True, verbose_name="꿈 유형")

    class Meta:
        verbose_name = "꿈 유형"
        verbose_name_plural = "꿈 유형 목록"

    def __str__(self):
        return self.LABELS.get(self.type, self.type)


class Diary(models.Model):
    """사용자가 기록한 꿈 일기"""
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="diaries", verbose_name="작성자",
    )
    interpretation = models.ForeignKey(
        Interpretation, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="diary_entries", verbose_name="해몽",
    )
    emotion = models.ForeignKey(
        Emotion, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="diaries", verbose_name="감정",
    )
    dream_type = models.ForeignKey(
        DreamType, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="diaries", verbose_name="꿈 유형",
    )
    date = models.DateTimeField(default=timezone.now, verbose_name="꿈꾼 날짜")

    class Meta:
        verbose_name = "꿈 일기"
        verbose_name_plural = "꿈 일기 목록"
        ordering = ['-date']

    def __str__(self):
        return f"{self.user}님의 꿈 일기 ({self.date:%Y-%m-%d %H:%M})"

    def get_absolute_url(self):
        return reverse('diary_detail', args=[self.pk])
