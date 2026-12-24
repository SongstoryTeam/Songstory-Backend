(() => {
    const STORAGE_KEY = 'songstory:reading';
    const MAX_ENTRIES = 30;

    function readAll() {
        try {
            const parsed = JSON.parse(window.localStorage.getItem(STORAGE_KEY) ?? '{}');
            return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {};
        } catch {
            return {};
        }
    }

    function writeAll(entries) {
        const newest = Object.entries(entries)
            .sort(([, a], [, b]) => b.at - a.at)
            .slice(0, MAX_ENTRIES);
        try {
            window.localStorage.setItem(STORAGE_KEY, JSON.stringify(Object.fromEntries(newest)));
        } catch {
            // Сховище недоступне (приватний режим, переповнення): закладка просто не збережеться.
        }
    }

    function isLocalPath(value) {
        if (typeof value !== 'string' || !value.startsWith('/') || value.startsWith('//')) return false;
        return new URL(value, window.location.origin).origin === window.location.origin;
    }

    function fill(template, values) {
        return template.replace(/\{(\w+)\}/g, (_, key) => values[key] ?? '');
    }

    function show(link, entry) {
        if (!entry || !isLocalPath(entry.url)) return;
        link.href = entry.url;
        link.querySelector('[data-continue-label]').textContent = fill(link.dataset.label, {
            book: entry.bookTitle,
            title: entry.title,
        });
        link.hidden = false;
    }

    function apply() {
        const mark = document.querySelector('[data-reading-mark]');
        if (mark) {
            const entries = readAll();
            entries[mark.dataset.book] = {
                bookTitle: mark.dataset.bookTitle,
                number: Number(mark.dataset.chapter),
                title: mark.dataset.title,
                url: mark.dataset.url,
                at: Date.now(),
            };
            writeAll(entries);
        }

        const bookLink = document.querySelector('[data-continue]');
        if (bookLink) show(bookLink, readAll()[bookLink.dataset.book]);

        const lastLink = document.querySelector('[data-continue-last]');
        if (lastLink) {
            const [latest] = Object.values(readAll()).sort((a, b) => b.at - a.at);
            show(lastLink, latest);
        }
    }

    apply();
    document.addEventListener('page:load', apply);
})();
