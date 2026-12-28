// Shared between the wiki and artist entry pages

function wrapPlainText(html) {
    const trimmed = (html || '').trim();
    if (!trimmed) return trimmed;
    if (/^<(p|ul|ol|table|h[1-6]|div|blockquote|pre)\b/i.test(trimmed)) return trimmed;
    return `<p>${trimmed}</p>`;
}

// The other lists resolve references and fill the Dradeck tables: the entry still shows without them
async function fetchEntryData(source, container) {
    const load = (name, fallback) =>
        name === source
            ? fetchJson(`data/${name}.json`, container)
            : fetchJson(`data/${name}.json`).catch(() => fallback);
    const [wiki, credits, dradeck] = await Promise.all([load('wiki', {}), load('credits', {}), load('dradeck', {})]);
    const artists = artistsOf(credits);
    return { wiki, artists, dradeck, pages: listPages(wiki, artists) };
}

function artistsOf({ team = [], categories = [] }) {
    return team
        .filter((person) => person.artist)
        .map((person) => {
            const memberships = categories.flatMap((category) =>
                category.members
                    .filter((member) => member.id === person.id)
                    .map((member) => (member.roles?.length ? member.roles : [category.title])),
            );
            return {
                ...person,
                roles: memberships.flat(),
                links: [person.link, ...(person.links || [])].filter(Boolean),
            };
        });
}

const pageColors = new Map();

function paintPage(element, id) {
    element.classList.add('type-cell');
    element.style.setProperty('--type', pageColors.get(id));
}

function listPages(wiki, artists) {
    const pages = new Map();
    const addPages = (pageFile, entries) =>
        entries.forEach(({ id, name, icon, color, category }) => {
            if (color) pageColors.set(id, color);
            if (pages.has(id)) return;
            pages.set(id, {
                id,
                name: name || id,
                icon,
                color,
                category,
                href: `${pageFile}?id=${encodeURIComponent(id)}`,
            });
        });
    addPages('wiki-page.html', wiki.entries || []);
    addPages('artist-page.html', artists);
    return pages;
}

function renderPageLink({ id, name, icon, href, color }) {
    const iconHTML = icon ? `<img class="wiki-ref-icon" src="${escapeHtml(icon)}" alt="">` : '';
    const typeAttr = color ? ` data-type="${escapeHtml(id)}"` : '';
    return `<a class="wiki-ref-link"${typeAttr} href="${escapeHtml(href)}">${iconHTML}${escapeHtml(name)}</a>`;
}

// A reference to a page is written @{id} or @id
const REFERENCE = /@\{([\w-]+)\}|@([\w-]+)/g;

function renderReferences(html, { pages }) {
    return (html || '').replace(REFERENCE, (match, bracedId, plainId) => {
        const page = pages.get(bracedId || plainId);
        return page ? renderPageLink(page) : match;
    });
}

function idsIn(html) {
    return Array.from(String(html || '').matchAll(REFERENCE), (match) => match[1] || match[2]);
}

function formatNumber(number) {
    return `#${String(number).replace(/\D/g, '').padStart(3, '0')}`;
}

const DRADECK_BLOCK = /<div class="dradeck">(.*?)<\/div>/gs;

// The pages an entry links to in its text. The cells colored by a type compare the entry
// with the other types (type effectiveness): they do not describe it.
function linksOf(entry, { pages }) {
    const html = [entry.intro, ...(entry.sections || []).map((section) => section.content)]
        .join('\n')
        .replace(DRADECK_BLOCK, '')
        .replace(/<td[^>]*class="type-[^"]*"[^>]*>.*?<\/td>/gs, '');
    return [...new Set(idsIn(html))].filter((id) => pages.has(id));
}

// data/dradeck.json: its columns, and one row per Dranima by the id of its wiki page
function tableOf({ dradeck, wiki, pages }) {
    const columns = (dradeck?.columns || []).map((column) => ({ ...column, key: column.key || column.title }));
    const rows = (dradeck?.rows || [])
        .filter((row) => pages.has(row.id))
        .sort((a, b) => formatNumber(a.number).localeCompare(formatNumber(b.number)));
    return { columns, rows, entries: wiki.entries || [] };
}

const rowOf = (entry, data) => tableOf(data).rows.find((row) => row.id === entry.id);

function typesOf(entry, data) {
    const row = rowOf(entry, data);
    const ids = tableOf(data).columns.flatMap((column) => idsIn(row?.[column.key]));
    return [...new Set(ids)].filter((id) => data.pages.get(id)?.category === 'type');
}

function genderCell(text) {
    const match = /^\s*(\d+)\s*\/\s*(\d+)\s*$/.exec(text);
    if (!match) return text;
    const part = (sex, value) =>
        `<span style="white-space:nowrap"><img class="wiki-ref-icon" src="images/wiki/gender/${sex.toLowerCase()}.png" alt="${sex}">${value}</span>`;
    return `${part('Male', match[1])} / ${part('Female', match[2])}`;
}

const FORMATS = { gender: genderCell, hex: formatNumber, page: (id) => `@{${id}}` };

// An empty cell shows "-": a last empty cell would be merged into the one before
function formatCell(column, value) {
    if (!value) return '-';
    const format = FORMATS[column.format] || String;
    return format(value);
}

/**
 * A Dradeck block of the content: <div class="dradeck">SELECT hex, dranima, type FROM dradeck WHERE type = @earth</div>
 * - SELECT: the columns, by title or key (all the columns of the table when left out); hex and dranima are the
 *   number and the page of the row
 * - FROM dradeck: optional, the only table
 * - WHERE: conditions joined by AND, "column = value" or "column != value" (keywords in any case); a value @page is a link, any other
 *   text is searched in the cell; a bare value or an unknown column looks in every column; "page" is the text of
 *   the Dranima's wiki page
 */
const DRADECK_EXTRA_COLUMNS = [
    { title: 'Hex', key: 'number', format: 'hex' },
    { title: 'Dranima', key: 'id', format: 'page' },
];
const squash = (text) =>
    String(text || '')
        .toLowerCase()
        .replace(/[^a-z0-9]/g, '');

function readDradeckQuery(query) {
    const text = Object.assign(document.createElement('textarea'), { innerHTML: query }).value.trim();
    const match = /^select\s+(.*?)(?:\s+from\s+\w+)?(?:\s+where\s+(.*))?$/is.exec(text);
    if (!match) return { select: null, where: text.replace(/^where\s+/i, '') };
    return { select: match[1], where: match[2] || '' };
}

function dradeckTable(query, data) {
    const { columns, rows, entries } = tableOf(data);
    const allColumns = [...DRADECK_EXTRA_COLUMNS, ...columns];
    const findColumn = (name) =>
        allColumns.find((column) => squash(column.title) === squash(name) || squash(column.key) === squash(name));
    const { select, where } = readDradeckQuery(query);
    const shown = select && select.trim() !== '*' ? select.split(',').map(findColumn).filter(Boolean) : columns;

    const cellText = (row, column) => (column.key === 'id' ? `@{${row.id}}` : row[column.key] || '');
    const pageText = (row) =>
        linksOf(entries.find((entry) => entry.id === row.id) || {}, data)
            .map((id) => `@{${id}}`)
            .join(' ');
    const textOf = (row, name) => {
        if (squash(name) === 'page') return pageText(row);
        const column = findColumn(name);
        return (column ? [column] : allColumns).map((column) => cellText(row, column)).join(' ');
    };
    const matches = (row, condition) => {
        const [, name = '', not, value] = /^(?:(.*?)\s*(!)?=\s*)?(.*)$/s.exec(condition.trim());
        const text = textOf(row, name);
        const ids = idsIn(value);
        const found = ids.length
            ? ids.every((id) => idsIn(text).includes(id))
            : text.toLowerCase().includes(value.toLowerCase());
        return not ? !found : found;
    };

    const conditions = where.split(/\s+and\s+/i).filter((condition) => condition.trim());
    const found = rows.filter((row) => conditions.every((condition) => matches(row, condition)));
    if (!found.length || !shown.length) return '';
    const tr = (cells, tag) => `<tr>${cells.map((cell) => `<${tag}>${cell}</${tag}>`).join('')}</tr>`;
    const header = tr(
        shown.map((column) => escapeHtml(column.title)),
        'th',
    );
    const body = found
        .map((row) =>
            tr(
                shown.map((column) => formatCell(column, row[column.key])),
                'td',
            ),
        )
        .join('');
    return `<table>${header}${body}</table>`;
}

function renderDradeckBlocks(html, data) {
    return html.replace(DRADECK_BLOCK, (match, query) => dradeckTable(query, data));
}

function paintTypeClasses(block) {
    block.querySelectorAll('[class*="type-"]').forEach((element) => {
        const id = Array.from(element.classList, (name) => name.replace(/^type-/, '')).find((name) =>
            pageColors.has(name),
        );
        if (id) paintPage(element, id);
    });
}

// Trailing empty cells become one cell: no useless separator lines. A colored cell keeps its width.
function mergeTrailingEmptyCells(table) {
    table.querySelectorAll('tr').forEach((row) => {
        const cells = Array.from(row.cells);
        let last = cells.length - 1;
        while (last > 0 && !cells[last].textContent.trim() && !cells[last].children.length) last--;
        if (last === cells.length - 1) return;
        const colored = cells[last].className || cells[last].getAttribute('style');
        const target = cells[colored ? last + 1 : last];
        target.colSpan = cells.length - cells.indexOf(target);
        cells.slice(cells.indexOf(target) + 1).forEach((cell) => cell.remove());
    });
}

function markTotalRows(table) {
    table.querySelectorAll('tr').forEach((row) => {
        if (/^total$/i.test(row.cells[0]?.textContent.trim())) row.classList.add('wiki-total');
    });
}

// The parts of a cell holding only types: "@{slice} (Lv.1)", "@{fire} / @{water}",
// or "@{fish} / Snake" where a plain word (a DNA without a page) is a part too
function typeParts(cell) {
    const links = Array.from(cell.querySelectorAll('a[data-type]'));
    const rest = links.reduce((text, link) => text.replace(link.textContent, ''), cell.textContent);
    if (links.length && /^[\s/]*(\([^)]*\))?[\s/]*$/.test(rest)) return links;

    const words = rest.split('/').map((text) => text.trim());
    if (!links.length || !words.some((word) => word) || cell.children.length !== links.length) return [];
    const parts = [];
    cell.childNodes.forEach((node) => {
        if (node.nodeType === Node.ELEMENT_NODE) return parts.push(node);
        node.textContent.split('/').forEach((text) => {
            if (text.trim()) parts.push(Object.assign(document.createElement('span'), { textContent: text.trim() }));
        });
    });
    return parts;
}

// A cell of one type takes its color. A column where some cells hold several types
// becomes as many columns, the header and the other cells spanning them.
function splitTypeColumns(table) {
    const widths = new Map();
    table.querySelectorAll('td:not([class])').forEach((cell) => {
        const parts = typeParts(cell);
        if (parts.length === 1) paintPage(cell, parts[0].dataset.type);
        else if (parts.length) widths.set(cell.cellIndex, Math.max(widths.get(cell.cellIndex) || 0, parts.length));
    });
    // From the last column to the first, so the indexes of the next ones stay valid
    Array.from(widths)
        .sort((a, b) => b[0] - a[0])
        .forEach(([index, width]) => {
            table.querySelectorAll('tr').forEach((row) => splitCell(row.cells[index], width));
        });
}

function splitCell(cell, width) {
    if (!cell) return;
    const parts = cell.className ? [] : typeParts(cell);
    if (parts.length < 2) {
        cell.colSpan = width;
        return;
    }
    cell.replaceWith(
        ...parts.map((part, i) => {
            const td = document.createElement('td');
            if (part.dataset.type) paintPage(td, part.dataset.type);
            td.colSpan = i === parts.length - 1 ? width - i : 1;
            td.appendChild(part);
            return td;
        }),
    );
}

const SHORT_CELL_LENGTH = 28;

function markShortCells(table) {
    table.querySelectorAll('th, td').forEach((cell) => {
        if (cell.textContent.trim().length <= SHORT_CELL_LENGTH) cell.classList.add('nowrap');
    });
}

// Only the table scrolls when it is too wide, the text keeps flowing around the infobox
function wrapInScroller(table) {
    const scroller = document.createElement('div');
    scroller.className = 'wiki-table-scroll';
    table.replaceWith(scroller);
    scroller.appendChild(table);
}

function linkPicturesToFullSize(block) {
    block.querySelectorAll(':is(.gallery-images, .news-update-images) img').forEach((img) => {
        if (img.closest('a')) return;
        const link = document.createElement('a');
        link.href = img.getAttribute('src');
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        img.replaceWith(link);
        link.appendChild(img);
    });
}

function createRichBlock(className, rawHtml) {
    const block = document.createElement('div');
    block.className = `${className} rich-content`;
    block.innerHTML = wrapPlainText(sanitizeHtml(rawHtml || ''));
    paintTypeClasses(block);
    block.querySelectorAll('table').forEach((table) => {
        table.classList.add('wiki-table');
        mergeTrailingEmptyCells(table);
        markTotalRows(table);
        splitTypeColumns(table);
        markShortCells(table);
        wrapInScroller(table);
    });
    linkPicturesToFullSize(block);
    return block;
}

// Each ?id= entry gets its own canonical URL and snippet, or search engines would merge them all into the bare template page
function updateEntrySeoMeta(entry, page, title) {
    const url = `https://dranima.com/${page}?id=${encodeURIComponent(entry.id)}`;
    const setAttr = (selector, attr, value) => document.querySelector(selector)?.setAttribute(attr, value);

    setAttr('link[rel="canonical"]', 'href', url);
    setAttr('meta[property="og:url"]', 'content', url);
    setAttr('meta[property="og:title"]', 'content', title);
    setAttr('meta[name="twitter:title"]', 'content', title);

    if (!entry.intro) return;
    const intro = document.createElement('div');
    intro.innerHTML = sanitizeHtml(entry.intro);
    const text = (intro.textContent || '').replace(/\s+/g, ' ').trim();
    if (!text) return;
    const description = text.length > 155 ? `${text.slice(0, 152)}…` : text;
    setAttr('meta[name="description"]', 'content', description);
    setAttr('meta[property="og:description"]', 'content', description);
    setAttr('meta[name="twitter:description"]', 'content', description);
}

function createBackLink(href, label) {
    const backLink = document.createElement('a');
    backLink.href = href;
    backLink.className = 'btn wiki-page-back';
    const arrow = document.createElement('img');
    arrow.src = 'images/icons/back.svg';
    arrow.alt = '';
    backLink.append(arrow, label);
    return backLink;
}

function renderNotFound(container, backLink, title, msg) {
    document.querySelector('meta[name="robots"]')?.setAttribute('content', 'noindex');

    const wrapper = document.createElement('div');
    wrapper.className = 'wiki-page-notfound';

    const heading = document.createElement('h2');
    heading.className = 'title';
    heading.textContent = title;
    wrapper.appendChild(heading);

    if (msg) {
        const p = document.createElement('p');
        p.className = 'wiki-page-notfound-msg';
        p.textContent = msg;
        wrapper.appendChild(p);
    }

    wrapper.appendChild(backLink);

    container.innerHTML = '';
    container.appendChild(wrapper);
}

function createPageHeader(name, icon) {
    const pageHeader = document.createElement('div');
    pageHeader.className = 'wiki-page-header';

    const titleRow = document.createElement('div');
    titleRow.className = 'wiki-page-title-row';

    if (icon) {
        const titleIcon = document.createElement('img');
        titleIcon.className = 'wiki-page-title-icon';
        titleIcon.src = icon;
        titleIcon.alt = `${name} icon`;
        titleRow.appendChild(titleIcon);
    }

    const titleH1 = document.createElement('h1');
    titleH1.className = 'title';
    titleH1.textContent = name;
    titleRow.appendChild(titleH1);
    pageHeader.appendChild(titleRow);
    return pageHeader;
}

function createAnchor(title, usedIds) {
    const base = title.trim().replace(/\s+/g, '_') || 'Section';
    let id = base;
    for (let n = 2; usedIds.has(id); n++) id = `${base}_${n}`;
    usedIds.add(id);
    return id;
}

function createSections(sections) {
    const usedIds = new Set();
    const container = document.createElement('div');
    sections.forEach((section) => {
        const sectionEl = document.createElement('div');
        sectionEl.className = 'wiki-page-section';

        const sectionTitle = document.createElement('h2');
        sectionTitle.className = 'title';
        sectionTitle.textContent = section.title;

        sectionEl.append(sectionTitle, section.content);
        sectionEl.querySelectorAll('h2, h3').forEach((heading) => {
            heading.id = createAnchor(heading.textContent, usedIds);
        });
        container.appendChild(sectionEl);
    });
    return container;
}

function createToc(sectionsContainer) {
    const toc = document.createElement('details');
    toc.className = 'wiki-page-toc';
    toc.open = matchMedia('(min-width: 1000px)').matches;
    const tocTitle = document.createElement('summary');
    const tocIcon = document.createElement('img');
    tocIcon.src = 'images/icons/contents.svg';
    tocIcon.alt = '';
    tocTitle.append(tocIcon, 'Contents');
    const nav = document.createElement('nav');
    nav.setAttribute('aria-label', 'Contents');
    toc.append(tocTitle, nav);

    const links = [];
    const addLink = (list, id, title) => {
        const li = document.createElement('li');
        const a = document.createElement('a');
        a.href = `#${encodeURIComponent(id)}`;
        a.textContent = title;
        li.appendChild(a);
        list.appendChild(li);
        links.push({ a, id });
        return li;
    };

    const list = document.createElement('ul');
    addLink(list, 'content', '(Top)');
    sectionsContainer.querySelectorAll('.wiki-page-section').forEach((section) => {
        const [title, ...subtitles] = section.querySelectorAll('h2, h3');
        const li = addLink(list, title.id, title.textContent);
        if (!subtitles.length) return;
        const sublist = document.createElement('ul');
        subtitles.forEach((subtitle) => addLink(sublist, subtitle.id, subtitle.textContent));
        li.appendChild(sublist);
    });
    nav.appendChild(list);

    const markCurrent = () => {
        const current =
            links.findLast(({ id }) => document.getElementById(id)?.getBoundingClientRect().top <= 100) || links[0];
        links.forEach(({ a }) => {
            if (a === current.a) a.setAttribute('aria-current', 'true');
            else a.removeAttribute('aria-current');
        });
    };
    window.addEventListener('scroll', markCurrent, { passive: true });
    markCurrent();
    return toc;
}

// The content comes after the page: the browser could not find the anchor of the URL yet
function scrollToHash() {
    if (!location.hash) return;
    document.getElementById(decodeURIComponent(location.hash.slice(1)))?.scrollIntoView({ behavior: 'instant' });
}

// A section that shows nothing is left out: a Dradeck table that no Dranima matches yet appears once one does
function createRichSections(sections, data) {
    return (sections || [])
        .map((section) => ({
            title: section.title,
            content: createRichBlock(
                'wiki-page-section-content',
                renderReferences(renderDradeckBlocks(section.content || '', data), data),
            ),
        }))
        .filter(({ content }) => content.textContent.trim() || content.querySelector('img, video, iframe'));
}

function infoboxLines(text) {
    return String(text || '')
        .split('\n')
        .map((line) => line.split(/:(.*)/s))
        .filter(([label, value]) => label.trim() && value?.trim())
        .map(([label, value]) => [label.trim(), [value.trim()]]);
}

// rows are [label, values]: a row without any value is skipped, so entries can be filled in progressively
function createInfobox(entry, rows) {
    const infobox = document.createElement('aside');
    infobox.className = 'infobox card';

    const title = document.createElement('p');
    title.className = 'infobox-title';
    title.textContent = entry.name;

    const image = document.createElement('img');
    image.className = 'infobox-image';
    image.src = entry.image || entry.icon || 'images/placeholder.webp';
    image.alt = entry.name;
    image.classList.toggle('infobox-image--sprite', !entry.image && Boolean(entry.icon));
    infobox.append(title, image);

    const list = document.createElement('dl');
    rows.forEach(([label, values]) => {
        const filled = values.filter(Boolean);
        if (!filled.length) return;

        const group = document.createElement('div');
        const dt = document.createElement('dt');
        dt.textContent = label;
        group.appendChild(dt);

        filled.forEach((value) => {
            const dd = document.createElement('dd');
            dd.append(value);
            group.appendChild(dd);
        });
        list.appendChild(group);
    });
    if (list.children.length) infobox.appendChild(list);
    return infobox;
}

function createLink(href, label) {
    const link = document.createElement('a');
    link.href = href;
    link.textContent = label;
    return link;
}

function createPageLink(page) {
    const template = document.createElement('template');
    template.innerHTML = renderPageLink(page);
    return template.content.firstChild;
}

function createNavbox(group, currentId, data) {
    const navbox = document.createElement('nav');
    navbox.className = 'wiki-navbox card';
    navbox.setAttribute('aria-label', group.name);

    const title = document.createElement('p');
    title.className = 'wiki-navbox-title';
    title.appendChild(createLink(group.href, group.name));

    const list = document.createElement('ul');
    group.entries
        .filter(({ id }) => id !== currentId)
        .forEach(({ id }) => {
            const li = document.createElement('li');
            li.appendChild(createPageLink(data.pages.get(id)));
            list.appendChild(li);
        });
    navbox.append(title, list);
    return navbox;
}

function renderEntryPage(container, entry, { infoboxRows, sections, lists = [], group, backLink, data }) {
    const sheet = document.createElement('div');
    sheet.className = 'wiki-sheet';
    const article = document.createElement('article');
    article.className = 'wiki-article';

    const sectionsContainer = createSections(sections);
    const intro = entry.intro || (sections.length || lists.length ? '' : 'This page is coming soon.');

    article.append(createPageHeader(entry.name, entry.image && entry.icon), createInfobox(entry, infoboxRows));
    if (intro) article.appendChild(createRichBlock('wiki-page-intro', renderReferences(intro, data)));
    article.appendChild(sectionsContainer);
    [...lists, group].filter(Boolean).forEach((list) => article.appendChild(createNavbox(list, entry.id, data)));
    article.appendChild(backLink);

    if (sections.length) sheet.appendChild(createToc(sectionsContainer));
    sheet.appendChild(article);
    container.innerHTML = '';
    container.appendChild(sheet);
    document.fonts.ready.then(() => fitTables(container));
    scrollToHash();
}

// A table too wide for its place gets smaller cells first, then broken lines, then shared columns
function fitTables(container) {
    container.querySelectorAll('.wiki-table-scroll').forEach((scroller) => {
        for (const className of ['wiki-table-scroll--compact', 'wiki-table-scroll--wrap', 'wiki-table-scroll--fit']) {
            if (scroller.scrollWidth <= scroller.clientWidth) return;
            scroller.classList.add(className);
        }
    });
}
