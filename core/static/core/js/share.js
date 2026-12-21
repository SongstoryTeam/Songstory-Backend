(() => {
    const DONE_CLASS = 'is-done';
    const FEEDBACK_MS = 2000;
    const TOUCH_QUERY = '(pointer: coarse)';

    function copyWithSelection(text) {
        const field = document.createElement('textarea');
        field.value = text;
        field.setAttribute('readonly', '');
        field.style.position = 'fixed';
        field.style.opacity = '0';
        document.body.append(field);
        field.select();
        const copied = document.execCommand('copy');
        field.remove();
        if (!copied) throw new Error('Copy command was rejected');
    }

    async function copyText(text) {
        if (navigator.clipboard?.writeText) {
            await navigator.clipboard.writeText(text);
            return;
        }
        copyWithSelection(text);
    }

    function showFeedback(button, message) {
        const label = button.querySelector('[data-share-label]');
        const original = label.dataset.original ?? label.textContent;
        label.dataset.original = original;
        label.textContent = message;
        button.classList.add(DONE_CLASS);
        clearTimeout(button.shareTimer);
        button.shareTimer = setTimeout(() => {
            label.textContent = original;
            button.classList.remove(DONE_CLASS);
        }, FEEDBACK_MS);
    }

    async function copyLink(button) {
        try {
            await copyText(button.dataset.shareUrl);
            showFeedback(button, button.dataset.shareDone);
        } catch {
            showFeedback(button, button.dataset.shareFailed);
        }
    }

    async function shareNatively(button) {
        try {
            await navigator.share({title: button.dataset.shareTitle, url: button.dataset.shareUrl});
        } catch (error) {
            if (error.name !== 'AbortError') await copyLink(button);
        }
    }

    document.addEventListener('click', (event) => {
        const button = event.target.closest('[data-share]');
        if (!button) return;
        if (navigator.share && window.matchMedia(TOUCH_QUERY).matches) {
            shareNatively(button);
        } else {
            copyLink(button);
        }
    });
})();
