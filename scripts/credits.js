(() => {
    function openInNewTab(link) {
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
    }

    function createMemberCard({ id, roles }, teamMap, artistIds) {
        const member = teamMap.get(id) || {};
        const isArtist = artistIds.has(id);
        const card = createCard({
            ...member,
            name: member.name || id,
            link: isArtist ? `artist-page.html?id=${id}` : member.link,
            labels: roles,
        });
        if (member.link && !isArtist) openInNewTab(card);
        return card;
    }

    function createCategory({ title, members }, teamMap, artistIds) {
        const category = document.createElement('div');
        category.className = 'credits-category';

        const heading = document.createElement('h2');
        heading.className = 'title';
        heading.textContent = title;
        category.appendChild(heading);

        category.appendChild(createCardRow(members.map((member) => createMemberCard(member, teamMap, artistIds))));
        return category;
    }

    function createGuest({ name = '', link }) {
        const span = document.createElement('span');
        span.className = 'guest-item';

        if (link && link !== 'none') {
            const a = document.createElement('a');
            a.href = link;
            openInNewTab(a);
            a.textContent = `- ${name}`;
            span.appendChild(a);
        } else {
            span.textContent = `- ${name}`;
        }
        return span;
    }

    async function initCredits() {
        const container = document.getElementById('credits-container');
        const guestContainer = document.getElementById('credits-guest-container');
        if (!container && !guestContainer) return;

        const creditsData = await fetchJson('data/credits.json', container || guestContainer);
        const { categories = [], guests = [], team } = creditsData;

        const artistIds = new Set((team || []).filter((person) => person.artist).map((person) => person.id));
        const teamMap = new Map((team || []).map((member) => [member.id, member]));

        if (container) {
            categories.forEach((category) => container.appendChild(createCategory(category, teamMap, artistIds)));
        }
        if (guestContainer) {
            guests.forEach((guest) => guestContainer.appendChild(createGuest(guest)));
        }
    }

    window.initCredits = initCredits;
})();
