(() => {
    const SIZE = {width: 1080, height: 1920};
    const CENTER = SIZE.width / 2;
    const MARGIN = 90;
    const TEXT_WIDTH = SIZE.width - MARGIN * 2;
    const COVER = {x: 340, y: 230, width: 400, height: 600, radius: 14};
    const RIBBON = {width: 72, inset: 36, top: 0, bottom: 360, notch: 34};
    const HEADING = {y: 940, size: 62, lineHeight: 76, maxLines: 2};
    const TRACKS = {gap: 90, rowHeight: 92, numberWidth: 70, titleSize: 38, artistSize: 30};
    const FOOTER = {siteY: 1765, urlY: 1815};

    function palette() {
        const styles = getComputedStyle(document.documentElement);
        const read = (name) => styles.getPropertyValue(name).trim();
        return {
            background: read('--clr-bg'),
            surface: read('--clr-shelf'),
            ink: read('--clr-ink'),
            muted: read('--clr-muted'),
            accent: read('--clr-accent'),
            display: read('--ff-display'),
            body: read('--ff-body'),
        };
    }

    async function loadFonts(theme, sample) {
        await Promise.allSettled([
            document.fonts.load(`600 ${HEADING.size}px ${theme.display}`, sample),
            document.fonts.load(`400 ${TRACKS.titleSize}px ${theme.body}`, sample),
            document.fonts.load(`500 ${TRACKS.titleSize}px ${theme.body}`, sample),
        ]);
    }

    function loadImage(source) {
        if (!source) return Promise.resolve(null);
        return new Promise((resolve) => {
            const image = new Image();
            image.onload = () => resolve(image);
            image.onerror = () => resolve(null);
            image.src = source;
        });
    }

    function truncate(context, text, width) {
        if (context.measureText(text).width <= width) return text;
        let end = text.length;
        while (end > 0 && context.measureText(`${text.slice(0, end)}…`).width > width) end -= 1;
        return `${text.slice(0, end).trimEnd()}…`;
    }

    function wrap(context, text, width, maxLines) {
        const words = text.split(/\s+/).filter(Boolean);
        const lines = [];
        while (words.length && lines.length < maxLines) {
            let line = words.shift();
            while (words.length && context.measureText(`${line} ${words[0]}`).width <= width) {
                line = `${line} ${words.shift()}`;
            }
            if (lines.length === maxLines - 1 && words.length) line = `${line} ${words.splice(0).join(' ')}`;
            lines.push(truncate(context, line, width));
        }
        return lines;
    }

    function write(context, text, x, y, {font, color, align = 'center', width = TEXT_WIDTH}) {
        context.font = font;
        context.fillStyle = color;
        context.textAlign = align;
        context.fillText(truncate(context, text, width), x, y);
    }

    function drawCover(context, theme, image, title) {
        context.save();
        context.beginPath();
        context.roundRect(COVER.x, COVER.y, COVER.width, COVER.height, COVER.radius);
        context.clip();
        context.fillStyle = theme.surface;
        context.fillRect(COVER.x, COVER.y, COVER.width, COVER.height);
        if (image) {
            const scale = Math.max(COVER.width / image.width, COVER.height / image.height);
            const width = image.width * scale;
            const height = image.height * scale;
            context.drawImage(image, COVER.x + (COVER.width - width) / 2, COVER.y + (COVER.height - height) / 2, width, height);
        } else {
            context.font = `600 40px ${theme.display}`;
            context.fillStyle = theme.ink;
            context.textAlign = 'center';
            wrap(context, title, COVER.width - 60, 5).forEach((line, index) => {
                context.fillText(line, CENTER, COVER.y + 180 + index * 56);
            });
        }
        context.restore();
    }

    function drawRibbon(context, theme) {
        const left = COVER.x + COVER.width - RIBBON.inset - RIBBON.width;
        context.beginPath();
        context.moveTo(left, RIBBON.top);
        context.lineTo(left + RIBBON.width, RIBBON.top);
        context.lineTo(left + RIBBON.width, RIBBON.bottom);
        context.lineTo(left + RIBBON.width / 2, RIBBON.bottom - RIBBON.notch);
        context.lineTo(left, RIBBON.bottom);
        context.closePath();
        context.fillStyle = theme.accent;
        context.fill();
    }

    function drawHeading(context, theme, story) {
        context.font = `600 ${HEADING.size}px ${theme.display}`;
        context.fillStyle = theme.ink;
        context.textAlign = 'center';
        const lines = wrap(context, story.heading, TEXT_WIDTH, HEADING.maxLines);
        lines.forEach((line, index) => context.fillText(line, CENTER, HEADING.y + index * HEADING.lineHeight));
        let bottom = HEADING.y + (lines.length - 1) * HEADING.lineHeight;
        const byline = [story.heading === story.book ? '' : story.book, story.author].filter(Boolean).join(', ');
        if (byline) {
            bottom += 62;
            write(context, byline, CENTER, bottom, {font: `400 34px ${theme.body}`, color: theme.muted});
        }
        return bottom;
    }

    function drawTracks(context, theme, story, top) {
        const textX = MARGIN + TRACKS.numberWidth;
        const width = TEXT_WIDTH - TRACKS.numberWidth;
        story.tracks.forEach((track, index) => {
            const y = top + index * TRACKS.rowHeight;
            write(context, String(index + 1), MARGIN, y, {
                font: `600 34px ${theme.display}`, color: theme.accent, align: 'left',
            });
            write(context, track.title, textX, y, {
                font: `500 ${TRACKS.titleSize}px ${theme.body}`, color: theme.ink, align: 'left', width,
            });
            write(context, track.artist, textX, y + 38, {
                font: `400 ${TRACKS.artistSize}px ${theme.body}`, color: theme.muted, align: 'left', width,
            });
        });
        if (story.more) {
            write(context, story.more, textX, top + story.tracks.length * TRACKS.rowHeight, {
                font: `400 ${TRACKS.artistSize}px ${theme.body}`, color: theme.muted, align: 'left', width,
            });
        }
    }

    async function render(story) {
        const theme = palette();
        const sample = [story.heading, story.book, story.author, ...story.tracks.map((track) => track.title)].join(' ');
        const [image] = await Promise.all([loadImage(story.cover), loadFonts(theme, sample)]);
        const canvas = document.createElement('canvas');
        canvas.width = SIZE.width;
        canvas.height = SIZE.height;
        const context = canvas.getContext('2d');
        context.fillStyle = theme.background;
        context.fillRect(0, 0, SIZE.width, SIZE.height);
        write(context, story.eyebrow, MARGIN, 170, {
            font: `500 36px ${theme.body}`, color: theme.muted, align: 'left', width: COVER.x + 160,
        });
        drawCover(context, theme, image, story.book);
        drawRibbon(context, theme);
        drawTracks(context, theme, story, drawHeading(context, theme, story) + TRACKS.gap);
        write(context, story.siteName, CENTER, FOOTER.siteY, {font: `600 40px ${theme.display}`, color: theme.ink});
        write(context, story.displayUrl, CENTER, FOOTER.urlY, {font: `400 28px ${theme.body}`, color: theme.accent});
        return new Promise((resolve, reject) => {
            canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('Canvas export failed'))), 'image/png');
        });
    }

    window.StoryRenderer = {render};
})();
