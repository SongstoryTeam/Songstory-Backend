(() => {
    const scripts = new Map();

    function loadApi(url, readyCallback, existing) {
        if (existing()) return Promise.resolve(existing());
        if (!scripts.has(url)) {
            scripts.set(url, new Promise((resolve, reject) => {
                const script = document.createElement('script');
                window[readyCallback] = (api) => resolve(api || existing());
                script.src = url;
                script.async = true;
                script.onerror = () => {
                    scripts.delete(url);
                    script.remove();
                    reject(new Error(`Player API failed to load: ${url}`));
                };
                document.head.append(script);
            }));
        }
        return scripts.get(url);
    }

    async function youtube({apiUrl, mount, track, events}) {
        const YT = await loadApi(apiUrl, 'onYouTubeIframeAPIReady', () => (window.YT?.Player ? window.YT : null));
        const element = document.createElement('div');
        mount.append(element);

        return new Promise((resolve) => {
            const player = new YT.Player(element, {
                host: new URL(track.embed).origin,
                width: '100%',
                height: '100%',
                playerVars: {playsinline: 1, rel: 0, origin: window.location.origin},
                events: {
                    onReady: () => resolve({
                        load(next, {autoplay, position}) {
                            const request = {videoId: next.media, startSeconds: position};
                            if (autoplay) player.loadVideoById(request);
                            else player.cueVideoById(request);
                        },
                        play: () => player.playVideo(),
                        pause: () => player.pauseVideo(),
                        position: () => player.getCurrentTime() || 0,
                    }),
                    onStateChange: ({data}) => {
                        if (data === YT.PlayerState.PLAYING) events.playing(true);
                        if (data === YT.PlayerState.PAUSED) events.playing(false);
                        if (data === YT.PlayerState.ENDED) events.ended();
                    },
                    onError: () => events.failed(),
                },
            });
        });
    }

    const MS_PER_SECOND = 1000;
    const END_TOLERANCE_MS = 1000;

    async function spotify({apiUrl, mount, track, events}) {
        const IFrameAPI = await loadApi(apiUrl, 'onSpotifyIframeApiReady', () => null);
        const element = document.createElement('div');
        mount.append(element);

        return new Promise((resolve) => {
            IFrameAPI.createController(element, {uri: track.media, width: '100%', height: '100%'}, (controller) => {
                let position = 0;
                let armed = false;
                let resumeAt = 0;

                controller.addListener('playback_update', ({data}) => {
                    const nearEnd = data.duration > 0 && data.duration - data.position <= END_TOLERANCE_MS;
                    position = data.position / MS_PER_SECOND;
                    if (!data.isPaused && !nearEnd) {
                        armed = true;
                        if (resumeAt) controller.seek(resumeAt);
                        resumeAt = 0;
                    }
                    if (armed && nearEnd) {
                        armed = false;
                        events.ended();
                        return;
                    }
                    events.playing(!data.isPaused);
                });

                controller.addListener('ready', () => resolve({
                    load(next, options) {
                        armed = false;
                        position = options.position;
                        resumeAt = options.position;
                        controller.loadUri(next.media);
                        if (options.autoplay) controller.play();
                    },
                    play: () => controller.resume(),
                    pause: () => controller.pause(),
                    position: () => position,
                }));
            });
        });
    }

    window.queueAdapters = {youtube, spotify};
})();
