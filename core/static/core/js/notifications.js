(() => {
    const ROOT = '[data-notifications]';

    const parts = (root) => ({
        toggle: root.querySelector('[data-notifications-toggle]'),
        panel: root.querySelector('[data-notifications-panel]'),
        list: root.querySelector('[data-notifications-list]'),
        badge: root.querySelector('[data-notifications-badge]'),
    });

    function showState(list, text) {
        const state = document.createElement('p');
        state.className = 'notifications-popover__state';
        state.textContent = text;
        list.replaceChildren(state);
    }

    function updateBadge(root, unread) {
        const {toggle, badge} = parts(root);
        const cap = Number(root.dataset.badgeCap);
        badge.hidden = !unread;
        badge.textContent = unread > cap ? `${cap}+` : unread;
        toggle.setAttribute('aria-label', unread ? `${root.dataset.label}: ${unread} нових` : root.dataset.label);
    }

    function close(root, {restoreFocus = false} = {}) {
        const {toggle, panel} = parts(root);
        if (panel.hidden) return;
        panel.hidden = true;
        toggle.setAttribute('aria-expanded', 'false');
        if (restoreFocus) toggle.focus();
    }

    async function load(root) {
        const {panel, list} = parts(root);
        showState(list, root.dataset.loading);
        try {
            const response = await fetch(root.dataset.url, {
                method: 'POST',
                headers: {'X-CSRFToken': panel.querySelector('[name="csrfmiddlewaretoken"]').value},
                redirect: 'error',
            });
            if (!response.ok) throw new Error(`Notifications request failed: ${response.status}`);
            list.innerHTML = await response.text();
            updateBadge(root, Number(list.firstElementChild.dataset.unread));
            window.applyIconSizes?.();
            window.lucide?.createIcons();
        } catch (error) {
            showState(list, root.dataset.error);
        }
    }

    function open(root) {
        const {toggle, panel} = parts(root);
        panel.hidden = false;
        toggle.setAttribute('aria-expanded', 'true');
        panel.focus();
        load(root);
    }

    document.addEventListener('click', (event) => {
        const root = event.target.closest(ROOT);
        document.querySelectorAll(ROOT).forEach((other) => other !== root && close(other));
        if (!root) return;
        if (event.target.closest('a[href]')) close(root);
        else if (event.target.closest('[data-notifications-toggle]')) {
            if (parts(root).panel.hidden) open(root);
            else close(root);
        }
    });

    document.addEventListener('keydown', (event) => {
        if (event.key !== 'Escape') return;
        document.querySelectorAll(ROOT).forEach((root) => close(root, {restoreFocus: true}));
    });

    document.addEventListener('focusin', (event) => {
        document.querySelectorAll(ROOT).forEach((root) => {
            if (!root.contains(event.target)) close(root);
        });
    });
})();
