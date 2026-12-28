(() => {
    function normalizeWikiData(data) {
        return {
            ...data,
            categories: data.categories || [],
            entries: (data.entries || []).map((entry) => ({
                ...entry,
                name: entry.name || entry.id,
                category: entry.category || null,
                icon: entry.icon || null,
                image: entry.image || null,
                intro: entry.intro || null,
                sections: Array.isArray(entry.sections) ? entry.sections : [],
            })),
        };
    }

    function chunkArray(arr, size) {
        const out = [];
        for (let i = 0; i < arr.length; i += size) out.push(arr.slice(i, i + size));
        return out;
    }

    function createEntryLink({ name, icon, href }) {
        const link = document.createElement('a');
        link.className = 'wiki-entry-link';
        link.href = href;

        if (icon) {
            const img = document.createElement('img');
            img.className = 'wiki-entry-icon';
            img.src = icon;
            img.alt = '';
            link.appendChild(img);
        }

        const nameSpan = document.createElement('span');
        nameSpan.textContent = name;
        link.appendChild(nameSpan);
        return link;
    }

    async function initWiki() {
        const container = document.getElementById('wiki-container');
        if (!container) return;

        const data = await fetchEntryData('wiki', container);
        const { categories, entries } = normalizeWikiData(data.wiki);

        container.innerHTML = '';
        const shown = categories.filter((category) => !category.hidden);
        const hidden = categories.filter((category) => category.hidden);
        [...chunkArray(shown, 3), ...chunkArray(hidden, 3)].forEach((group) => {
            const groupEl = document.createElement('div');
            groupEl.className = 'wiki-group';
            group.forEach((category) => groupEl.appendChild(createCategoryColumn(category, entries, data)));
            container.appendChild(groupEl);
        });

        const noResults = document.createElement('p');
        noResults.className = 'no-results';
        noResults.setAttribute('role', 'status');
        container.appendChild(noResults);

        const search = document.getElementById('wiki-search');

        function filterEntries() {
            const query = search.value.trim().toLowerCase();
            container.querySelectorAll('.wiki-column').forEach((col) => {
                const links = [...col.querySelectorAll('.wiki-entry-link')];
                links.forEach((link) => {
                    link.hidden = !link.textContent.toLowerCase().includes(query);
                });
                // A hidden category only comes out when the search finds something in it
                col.hidden = query ? links.every((link) => link.hidden) : 'secondary' in col.dataset;
            });
            noResults.textContent = container.querySelector('.wiki-column:not([hidden])') ? '' : 'No results found.';
        }

        search.addEventListener('input', filterEntries);
        filterEntries();
        scrollToHash();
    }

    function createCategoryColumn(category, entries, data) {
        const column = document.createElement('div');
        column.className = 'wiki-column card';
        column.id = category.id;
        if (category.hidden) column.dataset.secondary = '';

        const header = document.createElement('div');
        header.className = 'wiki-category-header';
        const heading = document.createElement('h2');
        heading.className = 'title';
        heading.textContent = category.name;
        header.appendChild(heading);
        column.appendChild(header);

        const list = document.createElement('div');
        list.className = 'wiki-entries-list';
        categoryEntries(category, entries, data).forEach((entry) =>
            list.appendChild(createEntryLink(data.pages.get(entry.id))),
        );
        column.appendChild(list);

        return column;
    }

    // The entries of a category: its own, or the ones of the file it is the list of (artists)
    function categoryEntries(category, entries, data) {
        return category.source ? data[category.source] : entries.filter((e) => e.category === category.id);
    }

    // A category with its entries, linked to its page ("page", or the page with its id), else to the wiki index
    function createGroup(category, entries, data) {
        return {
            name: category.name,
            href: data.pages.get(category.page || category.id)?.href || `wiki.html#${category.id}`,
            entries: categoryEntries(category, entries, data),
        };
    }

    async function initWikiPage() {
        const container = document.getElementById('wiki-page-container');
        if (!container) return;

        const entryId = new URLSearchParams(window.location.search).get('id');
        const backLink = createBackLink('wiki.html', 'Back to Wiki');

        if (!entryId) return renderNotFound(container, backLink, 'No entry specified');

        const data = await fetchEntryData('wiki', container);
        const { categories, entries } = normalizeWikiData(data.wiki);
        const entry = entries.find((e) => e.id === entryId);

        if (!entry)
            return renderNotFound(
                container,
                backLink,
                'Entry not found',
                `The wiki entry "${entryId}" does not exist.`,
            );

        document.title = `${entry.name} — Wiki — Dranima`;
        updateEntrySeoMeta(entry, 'wiki-page.html', document.title);

        const category = categories.find((c) => c.id === entry.category);
        const group = category && createGroup(category, entries, data);
        const number = rowOf(entry, data)?.number;
        const listedOnPage = group?.href.startsWith('wiki-page.html');
        renderEntryPage(container, entry, {
            infoboxRows: [
                ['Category', [group && createLink(group.href, group.name)]],
                ['Number', [number && formatNumber(number)]],
                ['Type', typesOf(entry, data).map((id) => createPageLink(data.pages.get(id)))],
                ...infoboxLines(entry.infobox),
            ],
            sections: createRichSections(entry.sections, data),
            lists: categories.filter((c) => c.page === entry.id).map((c) => createGroup(c, entries, data)),
            group,
            backLink: listedOnPage ? createBackLink(group.href, `Back to ${group.name}`) : backLink,
            data,
        });
    }

    window.initWiki = initWiki;
    window.initWikiPage = initWikiPage;
})();
