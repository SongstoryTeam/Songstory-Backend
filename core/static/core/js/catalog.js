document.addEventListener('change', (event) => {
    event.target.closest('[data-catalog-filters]')?.requestSubmit();
});
