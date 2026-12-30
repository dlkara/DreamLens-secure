from django.http import HttpResponse
from django.shortcuts import render, resolve_url


def alert_page(request, message, url=None, status=200):
    """안내창을 띄운 뒤 url로 이동한다. url이 없으면 이전 화면으로 돌아간다."""
    return render(request, 'alert.html', {
        'message': message, 'url': resolve_url(url) if url else '',
    }, status=status)


def index(request):
    return render(request, 'main.html')


def privacy(request):
    return render(request, 'privacy.html')


def custom_404(request, exception):
    if request.path.startswith('/static/'):
        return HttpResponse(status=404)
    return alert_page(request, "잘못된 접근입니다. 메인 페이지로 이동합니다.", url='index', status=404)
