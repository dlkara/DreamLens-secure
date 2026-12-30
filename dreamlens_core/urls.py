from django.urls import path

from .views import accounts, diaries, dreams, pages, reports

urlpatterns = [
    path('', pages.index, name='index'),
    path('privacy/', pages.privacy, name='privacy'),

    path('interpret/', dreams.dream_interpreter, name='dream_interpreter'),
    path('dict/', dreams.dream_dict, name='dream_dict'),
    path('combine/', dreams.dream_combiner, name='dream_combiner'),

    path('diary/list/', diaries.diary_list, name='diary_list_base'),
    path('diary/list/<int:yyyymm>', diaries.diary_list, name='diary_list'),
    path('diary/write/', diaries.diary_write, name='diary_write'),
    path('diary/writeOk/', diaries.diary_write, {'save': True}, name='diary_writeOk'),
    path('diary/detail/<int:pk>/', diaries.diary_detail, name='diary_detail'),
    path('diary/update/<int:pk>/', diaries.diary_update, name='diary_update'),
    path('diary/delete/', diaries.diary_delete, name='diary_delete'),

    path('report/', reports.report_base, name='report_base'),
    path('report/<int:yyyymm>/', reports.report, name='report'),

    path('login/', accounts.login_view, name='login'),
    path('logout/', accounts.logout_view, name='logout'),
    path('register/', accounts.register_view, name='register_user'),
    path('check-username/', accounts.check_username, name='check_username'),
    path('mypage/', accounts.mypage, name='mypage'),
    path('mypage/delete/', accounts.account_delete, name='account_delete'),
]
