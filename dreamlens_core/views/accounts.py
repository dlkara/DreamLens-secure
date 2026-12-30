from urllib.parse import urlsplit

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render, resolve_url
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from ..forms import AccountDeleteForm, MyPageForm, RegisterForm
from ..rate_limits import check_register_limit, check_username_limit
from .pages import alert_page

User = get_user_model()


def register_view(request):
    retry_after = check_register_limit(request) if request.method == 'POST' else 0
    if retry_after:
        # 입력값을 검사하면 이미 있는 아이디인지 드러나므로, 검사하지 않고 화면에 다시 채우기만 한다.
        entered = {name: request.POST.get(name, '') for name in ('username', 'nickname', 'birth', 'gender')}
        response = render(request, 'account/register.html', {
            'form': RegisterForm(initial=entered),
            'error': "가입 시도가 너무 많습니다. 잠시 후 다시 시도해주세요.",
        }, status=429)
        response['Retry-After'] = str(retry_after)
        return response

    form = RegisterForm(request.POST or None)
    if form.is_valid():
        form.save()
        messages.success(request, "회원가입이 완료되었습니다. 로그인 후 이용해주세요.", extra_tags='signup')
        return redirect('login')
    return render(request, 'account/register.html', {'form': form})


def check_username(request):
    retry_after = check_username_limit(request)
    if retry_after:
        return JsonResponse(
            {'error': "확인 횟수가 너무 많습니다. 잠시 후 다시 시도해주세요."},
            status=429, headers={'Retry-After': str(retry_after)},
        )
    username = request.GET.get('username', '')
    return JsonResponse({'exists': User.objects.filter(username=username).exists()})


def get_next_url(request):
    """로그인 후 이동할 주소. 다른 사이트로는 보내지 않는다."""
    def is_safe(url):
        return url_has_allowed_host_and_scheme(url, {request.get_host()}, require_https=request.is_secure())

    url = request.POST.get('next') or request.GET.get('next')
    if url:
        return url if is_safe(url) else resolve_url(settings.LOGIN_REDIRECT_URL)

    referer = request.META.get('HTTP_REFERER', '')
    # 가입 직후 로그인했을 때 가입 화면으로 되돌아가지 않도록 제외한다.
    account_pages = (resolve_url('register_user'), resolve_url('login'))
    if referer and is_safe(referer) and urlsplit(referer).path not in account_pages:
        return referer
    return resolve_url(settings.LOGIN_REDIRECT_URL)


def login_view(request):
    next_url = get_next_url(request)
    retry_after = 0

    if request.method == 'POST':
        user = authenticate(
            request, username=request.POST.get('username'), password=request.POST.get('password'),
        )
        if user is not None:
            login(request, user)
            return redirect(next_url)

        retry_after = getattr(request, 'login_retry_after', 0)
        if retry_after:
            messages.error(request, "로그인 시도가 너무 많습니다. 잠시 후 다시 시도해주세요.")
        else:
            messages.error(request, "아이디 또는 비밀번호가 틀렸습니다.")

    response = render(request, 'account/login.html', {'next': next_url}, status=429 if retry_after else 200)
    if retry_after:
        response['Retry-After'] = str(retry_after)
    return response


@require_POST
def logout_view(request):
    logout(request)
    return redirect('index')


@login_required
def mypage(request):
    # 저장에 실패한 값이 화면의 다른 곳(헤더의 닉네임 등)에 보이지 않도록 따로 불러온다.
    user = User.objects.get(pk=request.user.pk)
    form = MyPageForm(request.POST or None, instance=user, request=request)

    if form.is_valid():
        user = form.save()
        # 비밀번호를 바꾸면 다른 기기의 로그인은 모두 풀리고, 현재 로그인은 유지한다.
        if form.cleaned_data.get('password'):
            update_session_auth_hash(request, user)
        messages.success(request, "회원 정보가 수정되었습니다.")
        return redirect('mypage')
    return render(request, 'account/mypage.html', {'form': form})


@login_required
def account_delete(request):
    form = AccountDeleteForm(request.POST or None, request=request)
    if form.is_valid():
        # 해몽, 일기, 소셜 로그인 연결도 함께 삭제된다.
        User.objects.get(pk=request.user.pk).delete()
        logout(request)
        return alert_page(request, "회원 탈퇴가 완료되었습니다.", url='index')
    return render(request, 'account/delete.html', {'form': form})
