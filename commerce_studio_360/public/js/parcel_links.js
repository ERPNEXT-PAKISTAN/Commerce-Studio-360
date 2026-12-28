// Keep links on fixed courier hosts. Only a deliberate click leaves ERPNext.
window.CommerceParcel = (() => {
    const carriers = new Map([
        ['evri', 'https://www.evri.com/track-a-parcel'],
        ['hermesuk', 'https://www.evri.com/track-a-parcel'],
        ['royalmail', 'https://www.royalmail.com/track-your-item'],
        ['dpd', 'https://www.dpd.co.uk/'],
        ['dpduk', 'https://www.dpd.co.uk/'],
        ['dhl', 'https://www.dhl.com/gb-en/home/tracking.html'],
        ['dhlexpress', 'https://www.dhl.com/gb-en/home/tracking.html'],
        ['ups', 'https://www.ups.com/track?loc=en_GB'],
        ['fedex', 'https://www.fedex.com/en-gb/tracking.html']
    ]);
    function url(carrier, number) {
        const key = String(carrier || '').toLowerCase().replace(/[ .-]/g, '');
        const id = String(number || '').toUpperCase().replace(/[ -]/g, '');
        if (!/^[A-Z0-9]{6,48}$/.test(id) || !carriers.has(key)) return '';
        if ((key === 'evri' || key === 'hermesuk') && id.length === 16)
            return 'https://www.evri.com/track/parcel/' + id + '/details';
        if (key === 'royalmail') return carriers.get(key) + '#/tracking-results/' + id;
        return carriers.get(key);
    }
    function mount(container, carrier, number) {
        if (!container || !number) return;
        const group = document.createElement('span');
        group.style.cssText = 'display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:5px 0';
        const href = url(carrier,number);
        if (href) {
            const a = document.createElement('a');
            a.href = href;
            a.textContent = 'Track parcel ↗';
            a.rel = 'noopener noreferrer';
            a.target = '_blank';
            a.title = 'Open ' + carrier + ' tracking. Paste the number if requested.';
            a.style.cssText = 'font-size:12px;font-weight:600;color:#6544bb;white-space:nowrap';
            group.append(a);
        }
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'btn btn-xs btn-default light';
        button.style.cssText = 'font-size:12px;padding:3px 7px;white-space:nowrap';
        button.textContent = 'Copy number';
        button.onclick = async () => {
            try {
                await navigator.clipboard.writeText(String(number).trim());
                button.textContent = 'Copied';
                setTimeout(()=>button.textContent='Copy number',1800);
            } catch {
                window.prompt('Copy tracking number',String(number));
            }
        };
        group.append(button);
        container.append(group);
    }
    return {url, mount};
})();
