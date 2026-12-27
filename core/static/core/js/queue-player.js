(() => {
    const dock = document.querySelector('[data-player-dock]');
    if (!dock) return;

    const apis = JSON.parse(document.getElementById('player-apis').textContent);
    const storageKey = `${document.documentElement.dataset.cachePrefix}queue`;
    const stage = dock.querySelector('[data-player-stage]');
    const errorBox = dock.querySelector('[data-player-error]');
    const toggle = dock.querySelector('[data-player-toggle]');
    const previousButton = dock.querySelector('[data-player-prev]');
    const nextButton = dock.querySelector('[data-player-next]');
    const sizeButton = dock.querySelector('[data-player-size]');
    const sizeKey = `${document.documentElement.dataset.cachePrefix}player-mini`;
    const part = (name) => dock.querySelector(`[data-player-${name}]`);

    const adapters = new Map();
    let state = null;
    let active = null;
    let generation = 0;
    let requested = 0;
    let playing = false;

    const currentTrack = () => state.tracks[state.index];

    function save() {
        if (!state) return;
        if (active) state.position = active.position();
        try {
            sessionStorage.setItem(storageKey, JSON.stringify({...state, playing}));
        } catch (error) {
            return;
        }
    }

    function restore() {
        try {
            const saved = JSON.parse(sessionStorage.getItem(storageKey));
            return saved?.tracks?.[saved.index] ? saved : null;
        } catch (error) {
            return null;
        }
    }

    function showError(message) {
        errorBox.textContent = message || '';
        errorBox.hidden = !message;
    }

    function setPlaying(value) {
        playing = value;
        if (value) {
            showError('');
        }
        dock.classList.toggle('is-playing', value);
        toggle.setAttribute('aria-label', value ? dock.dataset.pauseLabel : dock.dataset.playLabel);
        markCurrent();
    }

    function setMini(mini) {
        dock.classList.toggle('is-mini', mini);
        sizeButton.setAttribute('aria-label', mini ? dock.dataset.expandLabel : dock.dataset.shrinkLabel);
    }

    function storedMini() {
        try {
            const saved = localStorage.getItem(sizeKey);
            if (saved !== null) return saved === 'true';
        } catch (error) {
            return window.matchMedia(dock.dataset.compactQuery).matches;
        }
        return window.matchMedia(dock.dataset.compactQuery).matches;
    }

    function toggleSize() {
        const mini = !dock.classList.contains('is-mini');
        setMini(mini);
        try {
            localStorage.setItem(sizeKey, String(mini));
        } catch (error) {
            return;
        }
    }

    function markCurrent() {
        const id = state ? String(currentTrack().id) : null;
        document.querySelectorAll('[data-track-id]').forEach((card) => {
            const current = card.dataset.trackId === id;
            card.classList.toggle('is-current', current);
            card.classList.toggle('is-playing', current && playing);
            card.querySelector('[data-play]')?.setAttribute('aria-pressed', String(current && playing));
        });
    }

    function render() {
        const track = currentTrack();
        part('title').textContent = track.title;
        part('artist').textContent = track.artist;
        part('queue').textContent = state.title;
        part('position').textContent = dock.dataset.positionLabel
            .replace('{index}', state.index + 1)
            .replace('{total}', state.tracks.length);
        part('link').href = track.url;
        previousButton.disabled = state.index === 0;
        nextButton.disabled = state.index === state.tracks.length - 1;
        dock.hidden = false;
        markCurrent();
    }

    function adapterFor(track) {
        const {platform} = track;
        if (!adapters.has(platform)) {
            const mount = document.createElement('div');
            mount.className = 'player-dock__screen';
            mount.dataset.platform = platform;
            stage.append(mount);
            const isCurrent = () => state && currentTrack().platform === platform;
            const events = {
                playing: (value) => isCurrent() && setPlaying(value),
                ended: () => isCurrent() && advance(),
                failed: () => isCurrent() && skipBroken(),
            };
            const pending = window.queueAdapters[platform]({apiUrl: apis[platform], mount, track, events})
                .catch((error) => {
                    adapters.delete(platform);
                    mount.remove();
                    throw error;
                });
            adapters.set(platform, pending);
        }
        return adapters.get(platform);
    }

    async function start({autoplay, position = 0}) {
        const ticket = ++generation;
        const track = currentTrack();
        state.position = position;
        active?.pause();
        active = null;
        setPlaying(false);
        showError('');
        render();
        stage.querySelectorAll('[data-platform]').forEach((screen) => {
            screen.hidden = screen.dataset.platform !== track.platform;
        });
        try {
            const adapter = await adapterFor(track);
            if (ticket !== generation) return;
            stage.querySelectorAll('[data-platform]').forEach((screen) => {
                screen.hidden = screen.dataset.platform !== track.platform;
            });
            active = adapter;
            adapter.load(track, {autoplay, position});
            save();
        } catch (error) {
            if (ticket === generation) showError(dock.dataset.loadError);
        }
    }

    function move(step) {
        const index = state.index + step;
        if (index < 0 || index >= state.tracks.length) return false;
        state.index = index;
        start({autoplay: true});
        return true;
    }

    function advance() {
        if (!move(1)) {
            setPlaying(false);
            save();
        }
    }

    function skipBroken() {
        if (move(1)) return;
        setPlaying(false);
        showError(dock.dataset.playbackError);
    }

    async function open(button, source, trackId) {
        const ticket = ++requested;
        button.disabled = true;
        try {
            const response = await fetch(source, {headers: {Accept: 'application/json'}});
            if (!response.ok) throw new Error(`Queue request failed: ${response.status}`);
            const queue = await response.json();
            if (ticket !== requested || !queue.tracks.length) return;
            const index = trackId ? queue.tracks.findIndex((track) => String(track.id) === trackId) : 0;
            if (index < 0) {
                dock.hidden = false;
                showError(dock.dataset.queueError);
                return;
            }
            state = {source, title: queue.title, tracks: queue.tracks, index, position: 0};
            await start({autoplay: true});
        } catch (error) {
            dock.hidden = false;
            showError(dock.dataset.queueError);
        } finally {
            button.disabled = false;
        }
    }

    function togglePlayback() {
        if (!state) return;
        if (!active) start({autoplay: true, position: state.position});
        else if (playing) active.pause();
        else active.play();
    }

    function playCard(button) {
        const {trackId} = button.closest('[data-track-id]').dataset;
        if (state && String(currentTrack().id) === trackId) {
            togglePlayback();
            return;
        }
        const scope = button.closest('[data-queue-scope]') ?? document;
        const source = scope.querySelector('[data-queue-url]')?.dataset.queueUrl;
        if (!source) return;
        const index = state?.source === source
            ? state.tracks.findIndex((track) => String(track.id) === trackId)
            : -1;
        if (index < 0) {
            open(button, source, trackId);
            return;
        }
        state.index = index;
        start({autoplay: true});
    }

    function close() {
        generation += 1;
        requested += 1;
        active?.pause();
        active = null;
        state = null;
        adapters.clear();
        stage.replaceChildren();
        setPlaying(false);
        showError('');
        dock.hidden = true;
        markCurrent();
        try {
            sessionStorage.removeItem(storageKey);
        } catch (error) {
            return;
        }
    }

    document.addEventListener('click', (event) => {
        const queueButton = event.target.closest('[data-queue-url]');
        if (queueButton) open(queueButton, queueButton.dataset.queueUrl);
        const cardButton = event.target.closest('[data-play]');
        if (cardButton) playCard(cardButton);
    });

    toggle.addEventListener('click', togglePlayback);
    previousButton.addEventListener('click', () => state && move(-1));
    nextButton.addEventListener('click', () => state && move(1));
    part('close').addEventListener('click', close);
    sizeButton.addEventListener('click', toggleSize);
    setMini(storedMini());

    new ResizeObserver(() => {
        document.documentElement.style.setProperty('--player-dock-space', `${dock.offsetHeight}px`);
    }).observe(dock);
    new MutationObserver(() => state && markCurrent())
        .observe(document.getElementById('main-content'), {childList: true, subtree: true});
    window.setInterval(() => playing && save(), Number(dock.dataset.saveInterval));
    window.addEventListener('pagehide', save);

    const saved = restore();
    if (saved) {
        const {playing: wasPlaying, ...queue} = saved;
        state = queue;
        start({autoplay: wasPlaying, position: queue.position});
    }
})();
