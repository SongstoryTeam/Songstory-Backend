(() => {
    const dock = document.querySelector('[data-player-dock]');
    if (!dock) return;

    const storageKey = `${document.documentElement.dataset.cachePrefix}player-position`;
    const handle = dock.querySelector('[data-player-handle]');
    const DRAG_SURFACES = '[data-player-handle], .player-dock__info, .player-dock__source';
    const KEY_STEP = 16;
    const KEY_MOVES = {
        ArrowLeft: [-1, 0],
        ArrowRight: [1, 0],
        ArrowUp: [0, -1],
        ArrowDown: [0, 1],
    };

    let wanted = load();
    let applied = {x: 0, y: 0};
    let drag = null;

    function load() {
        try {
            const saved = JSON.parse(localStorage.getItem(storageKey));
            if (Number.isFinite(saved?.x) && Number.isFinite(saved?.y)) return saved;
        } catch (error) {
            return {x: 0, y: 0};
        }
        return {x: 0, y: 0};
    }

    function save() {
        try {
            localStorage.setItem(storageKey, JSON.stringify(wanted));
        } catch (error) {
            return;
        }
    }

    const clamp = (value, min, max) => Math.min(Math.max(value, min), Math.max(min, max));

    function place(target) {
        if (dock.hidden) return;
        const rect = dock.getBoundingClientRect();
        const {clientWidth, clientHeight} = document.documentElement;
        applied = {
            x: clamp(target.x, applied.x - rect.left, applied.x + clientWidth - rect.right),
            y: clamp(target.y, applied.y - rect.top, applied.y + clientHeight - rect.bottom),
        };
        dock.style.setProperty('--drag-x', `${applied.x}px`);
        dock.style.setProperty('--drag-y', `${applied.y}px`);
    }

    function move(target) {
        place(target);
        wanted = {...applied};
    }

    dock.addEventListener('pointerdown', (event) => {
        if (event.button !== 0 || !event.target.closest(DRAG_SURFACES) || event.target.closest('a')) return;
        drag = {id: event.pointerId, x: event.clientX - applied.x, y: event.clientY - applied.y};
        dock.setPointerCapture(event.pointerId);
        dock.classList.add('is-dragging');
    });

    dock.addEventListener('pointermove', (event) => {
        if (drag?.id !== event.pointerId) return;
        move({x: event.clientX - drag.x, y: event.clientY - drag.y});
    });

    function release(event) {
        if (drag?.id !== event.pointerId) return;
        drag = null;
        dock.classList.remove('is-dragging');
        save();
    }

    dock.addEventListener('pointerup', release);
    dock.addEventListener('pointercancel', release);

    handle.addEventListener('keydown', (event) => {
        const direction = KEY_MOVES[event.key];
        if (!direction) return;
        event.preventDefault();
        move({x: applied.x + direction[0] * KEY_STEP, y: applied.y + direction[1] * KEY_STEP});
        save();
    });

    new ResizeObserver(() => place(wanted)).observe(dock);
    window.addEventListener('resize', () => place(wanted));
})();
