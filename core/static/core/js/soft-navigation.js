(() => {
    const dock = document.querySelector('[data-player-dock]');
    const main = document.getElementById('main-content');
    if (!dock || !main) return;

    let controller = null;
    let currentPath = window.location.pathname + window.location.search;
    let navigated = false;

    const scriptList = (root) =>
        [...root.querySelectorAll('script[src]')].map((script) => script.getAttribute('src'));
    const initialScripts = new Set(scriptList(document));
    const styleList = (root) =>
        [...root.querySelectorAll('head link[rel="stylesheet"]')].map((link) => link.getAttribute('href'));
    const initialStyles = new Set(styleList(document));

    function isCompatible(page) {
        return Boolean(page.getElementById('main-content'))
            && scriptList(page).every((source) => initialScripts.has(source))
            && styleList(page).every((source) => initialStyles.has(source));
    }

    function swapMessages(page) {
        document.querySelector('.messages-wrap')?.remove();
        const messages = page.querySelector('.messages-wrap');
        if (messages) main.before(messages);
    }

    function swapTopbarActions(page) {
        const fresh = page.querySelector('.topbar__actions');
        if (fresh) document.querySelector('.topbar__actions')?.replaceWith(fresh);
    }

    function syncNavigation(page) {
        const fresh = new Map(
            [...page.querySelectorAll('[data-sidebar] a[href]')].map((link) => [link.getAttribute('href'), link]),
        );
        document.querySelectorAll('[data-sidebar] a[href]').forEach((link) => {
            const match = fresh.get(link.getAttribute('href'));
            if (!match) return;
            link.className = match.className;
            if (match.hasAttribute('aria-current')) link.setAttribute('aria-current', match.getAttribute('aria-current'));
            else link.removeAttribute('aria-current');
        });
    }

    function show(page, url, scrollY) {
        document.title = page.title;
        swapMessages(page);
        swapTopbarActions(page);
        syncNavigation(page);
        main.replaceChildren(...page.getElementById('main-content').childNodes);
        document.dispatchEvent(new CustomEvent('page:load'));
        const anchor = url.hash && document.getElementById(decodeURIComponent(url.hash.slice(1)));
        if (scrollY === null && anchor) anchor.scrollIntoView();
        else window.scrollTo({top: scrollY ?? 0, behavior: 'instant'});
        main.tabIndex = -1;
        main.focus({preventScroll: true});
    }

    async function visit(address, {push, scrollY = null}) {
        controller?.abort();
        controller = new AbortController();
        const target = new URL(address, window.location.href);
        try {
            const response = await fetch(target, {signal: controller.signal, headers: {Accept: 'text/html'}});
            if (!response.ok || !response.headers.get('content-type')?.startsWith('text/html')) {
                throw new Error(`Page request failed: ${response.status}`);
            }
            const page = new DOMParser().parseFromString(await response.text(), 'text/html');
            if (!isCompatible(page)) throw new Error('Page needs a full load');
            const url = new URL(response.url);
            url.hash = target.hash;
            if (push) {
                history.replaceState({scrollY: window.scrollY}, '');
                history.pushState({}, '', url);
            }
            navigated = true;
            currentPath = url.pathname + url.search;
            show(page, url, scrollY);
        } catch (error) {
            if (error.name === 'AbortError') return;
            if (push) window.location.assign(target);
            else window.location.reload();
        }
    }

    function softLink(event) {
        if (event.defaultPrevented || event.button !== 0) return null;
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return null;
        const link = event.target.closest('a[href]');
        if (!link || link.hasAttribute('download') || (link.target && link.target !== '_self')) return null;
        const url = new URL(link.href);
        if (url.origin !== window.location.origin) return null;
        if (url.hash && url.pathname + url.search === currentPath) return null;
        return url;
    }

    document.addEventListener('click', (event) => {
        if (dock.hidden) return;
        const url = softLink(event);
        if (!url) return;
        event.preventDefault();
        visit(url, {push: true});
    });

    window.addEventListener('popstate', (event) => {
        if (!navigated || window.location.pathname + window.location.search === currentPath) return;
        visit(window.location.href, {push: false, scrollY: event.state?.scrollY ?? 0});
    });
})();
