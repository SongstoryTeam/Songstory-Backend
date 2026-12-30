(() => {
    const dialog = document.querySelector('[data-story-dialog]');
    if (!dialog) return;

    const status = dialog.querySelector('[data-story-status]');
    const preview = dialog.querySelector('[data-story-preview]');
    const shareButton = dialog.querySelector('[data-story-share]');
    const download = dialog.querySelector('[data-story-download]');

    let current = null;
    let requestId = 0;

    function reset() {
        if (current) URL.revokeObjectURL(current.objectUrl);
        current = null;
        preview.hidden = true;
        preview.removeAttribute('src');
        shareButton.hidden = true;
        download.hidden = true;
    }

    function present(story, blob) {
        const file = new File([blob], story.filename, {type: blob.type});
        const objectUrl = URL.createObjectURL(blob);
        current = {file, objectUrl, url: story.url, title: story.heading};
        preview.src = objectUrl;
        preview.hidden = false;
        download.href = objectUrl;
        download.download = story.filename;
        download.hidden = false;
        shareButton.hidden = !navigator.canShare?.({files: [file]});
        status.textContent = dialog.dataset.storyReady;
    }

    async function open(address) {
        const id = ++requestId;
        reset();
        status.textContent = dialog.dataset.storyLoading;
        dialog.showModal();
        try {
            const response = await fetch(address, {headers: {Accept: 'application/json'}});
            if (!response.ok) throw new Error(`Story request failed: ${response.status}`);
            const story = await response.json();
            const blob = await window.StoryRenderer.render(story);
            if (id === requestId && dialog.open) present(story, blob);
        } catch {
            if (id === requestId) status.textContent = dialog.dataset.storyFailed;
        }
    }

    document.addEventListener('click', (event) => {
        const trigger = event.target.closest('[data-story-url]');
        if (trigger) open(trigger.dataset.storyUrl);
    });

    shareButton.addEventListener('click', async () => {
        if (!current) return;
        try {
            await navigator.share({files: [current.file], title: current.title, url: current.url});
        } catch (error) {
            if (error.name !== 'AbortError') download.click();
        }
    });

    dialog.querySelector('[data-story-close]').addEventListener('click', () => dialog.close());
    dialog.addEventListener('close', () => {
        requestId += 1;
        reset();
    });
})();
