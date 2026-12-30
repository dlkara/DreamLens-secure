document.addEventListener('DOMContentLoaded', function () {
    const entriesByDayData = document.getElementById('entriesByDayData');
    let entriesByDay = {};

    if (entriesByDayData) {
        try {
            entriesByDay = JSON.parse(entriesByDayData.textContent);
        } catch (e) {
            console.error('JSON 파싱 오류:', e);
        }
    }

    const popup = document.getElementById('diary-popup');
    const popupClose = popup.querySelector('.popup-close');
    const popupDate = document.getElementById('popup-date');
    const popupText = document.getElementById('popup-text');

    document.querySelectorAll('.calendar td[data-day]').forEach(td => {
        td.addEventListener('click', function () {
            const day = parseInt(this.dataset.day);
            const entries = entriesByDay[day] || [];

            popupDate.textContent = `${day}일`;

            if (entries.length === 0) {
                popupText.innerHTML = `
                    <div class="popup-empty">
                        <div class="popup-empty-icon">😴</div>
                        <p>이 날에는 기록된 꿈이 없습니다.</p>
                        <p>새로운 꿈을 해몽해보세요!</p>
                    </div>
                `;
            } else {
                const list = document.createElement('ul');
                list.className = 'popup-list';

                entries.forEach(entry => {
                    const detailUrl = window.diaryDetailUrlTemplate.replace('0', entry.pk);

                    // 사용자가 입력한 값은 HTML로 해석되지 않도록 textContent로만 넣는다.
                    const item = document.createElement('li');
                    item.innerHTML = `
                        <a>
                            <div class="entry-info">
                                <div class="entry-header">
                                    <span class="entry-emotion"></span>
                                    <span class="entry-type"></span>
                                </div>
                                <div class="entry-preview"></div>
                            </div>
                        </a>
                    `;
                    item.querySelector('a').href = detailUrl;
                    item.querySelector('.entry-emotion').textContent = entry.icon;
                    item.querySelector('.entry-type').textContent = entry.dream_type;
                    item.querySelector('.entry-preview').textContent = entry.title || '(내용 없음)';
                    list.appendChild(item);
                });

                popupText.replaceChildren(list);
            }

            showPopup();
        });
    });

    function showPopup() {
        popup.classList.remove('hidden');
        document.body.style.overflow = 'hidden';

        setTimeout(() => {
            const content = popup.querySelector('.popup-content');
            content.style.animation = 'slideInUp 0.3s ease-out';
        }, 10);
    }

    function hidePopup() {
        popup.classList.add('hidden');
        document.body.style.overflow = '';
    }

    popupClose.addEventListener('click', hidePopup);

    popup.addEventListener('click', function (e) {
        if (e.target === popup) {
            hidePopup();
        }
    });

    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && !popup.classList.contains('hidden')) {
            hidePopup();
        }
    });

    if ('ontouchstart' in window) {
        document.querySelectorAll('.calendar td[data-day]').forEach(td => {
            td.addEventListener('touchstart', function () {
                this.style.transform = 'translateY(-2px)';
            });

            td.addEventListener('touchend', function () {
                setTimeout(() => {
                    this.style.transform = '';
                }, 150);
            });
        });
    }

    document.querySelectorAll('.calendar td[data-day]').forEach(td => {
        td.addEventListener('mouseenter', function () {
            if (window.innerWidth > 768) {
                this.style.transform = 'translateY(-2px) scale(1.02)';
                this.style.zIndex = '10';
            }
        });

        td.addEventListener('mouseleave', function () {
            if (window.innerWidth > 768) {
                this.style.transform = '';
                this.style.zIndex = '';
            }
        });
    });
});
