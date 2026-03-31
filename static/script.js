document.addEventListener('DOMContentLoaded', () => {
    const form = document.getElementById('extract-form');
    const urlInput = document.getElementById('url-input');
    const loader = document.getElementById('loader');
    const resultContainer = document.getElementById('result-container');
    const mediaGrid = document.getElementById('media-grid');
    const errorContainer = document.getElementById('error-container');
    const errorMessage = document.getElementById('error-message');
    const resultTitle = document.getElementById('result-title');
    const submitBtn = document.getElementById('submit-btn');
    const pasteBtn = document.getElementById('paste-btn');

    // Paste from clipboard logic
    pasteBtn.addEventListener('click', async () => {
        try {
            const text = await navigator.clipboard.readText();
            if (text) {
                urlInput.value = text;
                // Add a small animation/feedback
                pasteBtn.innerHTML = '<i class="fa-solid fa-check"></i> <span>已粘贴</span>';
                pasteBtn.style.color = '#4ade80';
                
                setTimeout(() => {
                    pasteBtn.innerHTML = '<i class="fa-regular fa-paste"></i> <span>粘贴</span>';
                    pasteBtn.style.color = '';
                }, 2000);

                // Optional: trigger extraction if valid URL
                if (isValidUrl(text.trim())) {
                    form.dispatchEvent(new Event('submit'));
                }
            }
        } catch (err) {
            console.error('无法读取剪贴板: ', err);
            // Fallback for some browsers or restricted contexts
            alert('无法读取剪贴板，请手动粘贴。');
        }
    });

    function isValidUrl(string) {
        try {
            const url = new URL(string.match(/https?:\/\/[^\s]+/)?.[0] || string);
            return url.protocol === "http:" || url.protocol === "https:";
        } catch (_) {
            return false;
        }
    }

    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        const url = urlInput.value.trim();
        if (!url) return;

        // Reset UI Context
        hideElements([resultContainer, errorContainer]);
        showElement(loader);
        setButtonState(true);
        mediaGrid.innerHTML = '';

        try {
            const response = await fetch('/api/extract', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ url })
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.detail || '解析失败，请检查链接或稍后重试');
            }

            if (!data.success || !data.media || data.media.length === 0) {
                throw new Error('未能从该链接提取到媒体文件');
            }

            // Render Results
            renderMedia(data);
            showElement(resultContainer);
            
        } catch (error) {
            errorMessage.textContent = error.message;
            showElement(errorContainer);
        } finally {
            hideElement(loader);
            setButtonState(false);
        }
    });

    function renderMedia(data) {
        resultTitle.textContent = data.title || '解析成功';

        data.media.forEach((item, index) => {
            const card = document.createElement('div');
            card.className = 'media-card';
            
            let mediaElement = '';
            
            if (item.type === 'video') {
                mediaElement = `
                    <video class="media-preview landscape" controls playsinline>
                        <source src="${item.url}" type="video/mp4">
                        您的浏览器不支持视频播放。
                    </video>
                `;
            } else if (item.type === 'image') {
                mediaElement = `
                    <img class="media-preview" src="${item.url}" alt="Extracted Image ${index + 1}" loading="lazy">
                `;
            }

            card.innerHTML = `
                ${mediaElement}
                <div class="media-actions">
                    <a href="${item.url}" target="_blank" class="download-btn" rel="noopener noreferrer">
                        <i class="fa-solid fa-download"></i> 新标签页打开 / 下载
                    </a>
                </div>
            `;
            
            mediaGrid.appendChild(card);
        });
    }

    // UI Helpers
    function setButtonState(disabled) {
        submitBtn.disabled = disabled;
        submitBtn.style.opacity = disabled ? '0.7' : '1';
        submitBtn.style.cursor = disabled ? 'not-allowed' : 'pointer';
    }

    function hideElements(elements) {
        elements.forEach(hideElement);
    }

    function hideElement(el) {
        if (!el.classList.contains('hidden')) {
            el.classList.add('hidden');
        }
    }

    function showElement(el) {
        if (el.classList.contains('hidden')) {
            el.classList.remove('hidden');
        }
    }
});
