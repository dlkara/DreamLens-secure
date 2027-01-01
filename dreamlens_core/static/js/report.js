document.addEventListener('DOMContentLoaded', () => {
    const selectorBox = document.getElementById('selectorBox');
    const monthDisplay = document.getElementById('monthDisplay');

    function toggleSelector(open) {
        selectorBox.classList.toggle('hidden', !open);
        monthDisplay.classList.toggle('active', open);
    }

    monthDisplay.addEventListener('click', () => toggleSelector(selectorBox.classList.contains('hidden')));
    document.addEventListener('click', e => {
        if (!selectorBox.contains(e.target) && !monthDisplay.contains(e.target)) {
            toggleSelector(false);
        }
    });
    document.getElementById('moveBtn').addEventListener('click', () => {
        const year = document.getElementById('yearSelect').value;
        const month = document.getElementById('monthSelect').value.padStart(2, '0');
        window.location.href = `/report/${year}${month}/`;
    });

    // 일기가 없는 달에는 차트 영역이 없다.
    if (!document.getElementById('dreamChart')) {
        return;
    }

    const { dreamTypes, emotions, keywords } = JSON.parse(document.getElementById('chartData').textContent);
    const dreamColors = { '길몽': '#22c55e', '일반몽': '#9ca3af', '흉몽': '#ef4444' };
    const pastelColors = [
        '#A5DEE5', '#BFFDAB', '#FAE88E', '#F8C3CD', '#CBCBFF', '#92F4BB',
        '#FFC8AF', '#DDA0DD', '#98FB98', '#F0E68C', '#FFB6C1', '#87CEEB',
    ];
    const vividColors = [
        '#FF6B6B', '#4ECDC4', '#FFB400', '#1A535C', '#4EBBFF',
        '#6A0572', '#3A86FF', '#8338EC', '#FF006E', '#4C4C4C',
    ];

    function drawPie(canvasId, entries, colors) {
        new Chart(document.getElementById(canvasId), {
            type: 'pie',
            data: {
                labels: entries.map(([label]) => label),
                datasets: [{
                    data: entries.map(([, count]) => count),
                    backgroundColor: colors,
                    borderWidth: 2,
                    borderColor: '#ffffff',
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: { padding: 20, font: { size: 14, family: "'Noto Sans KR', sans-serif" } },
                    },
                },
            },
        });
    }

    // 서버가 많은 순서로 보내므로 첫 항목이 가장 많다.
    const descriptions = {
        dream: `가장 많이 꾼 꿈 종류는 ${dreamTypes[0][0]}이네요!`,
        emotion: `가장 많이 느낀 감정은 ${emotions[0][0]}이네요!`,
    };

    function showTab(target) {
        document.querySelectorAll('.tab-btn').forEach(tab => {
            tab.classList.toggle('active', tab.dataset.target === target);
        });
        document.getElementById('dreamChartBox').classList.toggle('hidden', target !== 'dream');
        document.getElementById('emotionChartBox').classList.toggle('hidden', target !== 'emotion');
        document.getElementById('resultLabel').textContent = descriptions[target];
    }

    document.querySelectorAll('.tab-btn').forEach(tab => {
        tab.addEventListener('click', () => showTab(tab.dataset.target));
    });

    drawPie('dreamChart', dreamTypes, dreamTypes.map(([label]) => dreamColors[label] || '#ccc'));
    drawPie('emotionChart', emotions, pastelColors);
    showTab('dream');

    const wordCloudArea = document.getElementById('wordCloudArea');
    if (keywords.length === 0) {
        wordCloudArea.classList.add('nodata');
        wordCloudArea.textContent = '표시할 키워드가 없습니다';
        return;
    }
    const scale = wordCloudArea.offsetWidth / 1024;
    const maxCount = keywords[0][1];
    const minCount = keywords[keywords.length - 1][1];
    const minSize = 14;
    const maxSize = Math.min(Math.max(wordCloudArea.offsetWidth / 10, 28), 64);
    const sizeOf = count => (maxCount === minCount
        ? (minSize + maxSize) / 2
        : minSize + (count - minCount) / (maxCount - minCount) * (maxSize - minSize));
    // 좁은 화면에서는 긴 키워드가 영역에 들어가지 않아 통째로 빠지므로 줄여서 보여준다.
    const maxLength = Math.max(Math.floor(wordCloudArea.offsetWidth / 14) - 3, 8);
    const shorten = word => (word.length > maxLength ? `${word.slice(0, maxLength)}…` : word);
    WordCloud(wordCloudArea, {
        list: keywords.map(([word, count]) => [shorten(word), sizeOf(count)]),
        gridSize: Math.round(16 * scale),
        shrinkToFit: true,
        minSize: 10,
        fontFamily: "'Noto Sans KR', Arial, sans-serif",
        color: () => vividColors[Math.floor(Math.random() * vividColors.length)],
        rotateRatio: 0.1,
        backgroundColor: 'transparent',
        drawOutOfBound: false,
    });
});
