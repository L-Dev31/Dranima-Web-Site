(() => {
    function createArtistLink(url) {
        const link = document.createElement('a');
        link.href = /^(https?:\/\/|mailto:)/i.test(url) ? url : `https://${url}`;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.textContent = (link.hostname || link.pathname).replace(/^www\./, '');
        return link;
    }

    function createArtworkFigure({ title, image }) {
        const caption = title ? `<figcaption>${escapeHtml(title)}</figcaption>` : '';
        return `<figure><img loading="lazy" src="${escapeHtml(image)}" alt="${escapeHtml(title || 'Artwork')}">${caption}</figure>`;
    }

    async function initArtistPage() {
        const container = document.getElementById('artist-page-container');
        if (!container) return;

        const artistId = new URLSearchParams(window.location.search).get('id');
        const backLink = createBackLink('credits.html', 'Back to Credits');

        if (!artistId) return renderNotFound(container, backLink, 'No artist specified');

        const data = await fetchEntryData('credits', container);
        const artist = data.artists.find((a) => a.id === artistId);

        if (!artist)
            return renderNotFound(container, backLink, 'Artist not found', `The artist "${artistId}" does not exist.`);

        document.title = `${artist.name} — Artists — Dranima`;
        updateEntrySeoMeta(artist, 'artist-page.html', document.title);

        const sections = createRichSections(artist.sections, data);

        const artworks = (artist.artworks || []).filter((artwork) => artwork.image);
        if (artworks.length) {
            const gallery = `<div class="gallery-images">${artworks.map(createArtworkFigure).join('')}</div>`;
            sections.push({ title: 'Artworks', content: createRichBlock('wiki-page-section-content', gallery) });
        }

        renderEntryPage(container, artist, {
            infoboxRows: [
                ['Also known as', [artist.alias]],
                ['Roles', artist.roles || []],
                ['Links', (artist.links || []).map(createArtistLink)],
            ],
            sections,
            group: { name: 'Artists', href: 'credits.html', entries: data.artists },
            backLink,
            data,
        });
    }

    window.initArtistPage = initArtistPage;
})();
