(() => {
    const ACTIVE_CLASS = 'is-active';

    function apply(action, {active, count}) {
        document.querySelectorAll('form[data-toggle]').forEach((form) => {
            if (form.getAttribute('action') !== action) return;
            const button = form.querySelector('button[type="submit"]');
            button.classList.toggle(ACTIVE_CLASS, active);
            button.setAttribute('aria-pressed', String(active));
            form.querySelector('[data-toggle-count]').textContent = count;
        });
    }

    document.addEventListener('submit', async (event) => {
        const form = event.target.closest('form[data-toggle]');
        if (!form) return;
        event.preventDefault();
        if (form.dataset.pending) return;
        form.dataset.pending = 'true';
        const action = form.getAttribute('action');
        try {
            const response = await fetch(action, {
                method: 'POST',
                body: new FormData(form),
                headers: {Accept: 'application/json'},
            });
            if (!response.ok) throw new Error(`Toggle request failed: ${response.status}`);
            apply(action, await response.json());
        } catch (error) {
            form.submit();
        } finally {
            delete form.dataset.pending;
        }
    });
})();
