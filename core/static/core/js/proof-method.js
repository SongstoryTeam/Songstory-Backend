(() => {
    function sync() {
        const form = document.querySelector('[data-proof-form]');
        if (!form) return;
        const selected = form.querySelector('input[name="method"]:checked')?.value;
        form.querySelectorAll('[data-proof-method]').forEach((group) => {
            group.hidden = group.dataset.proofMethod !== selected;
        });
    }

    document.addEventListener('change', (event) => {
        if (event.target.matches('[data-proof-form] input[name="method"]')) sync();
    });
    document.addEventListener('page:load', sync);
    sync();
})();
