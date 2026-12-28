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
    function website(carrier) {
        const key = String(carrier || '').toLowerCase().replace(/[ .-]/g, '');
        return carriers.get(key) || '';
    }
    function url(carrier, number) {
        const site = website(carrier);
        const id = String(number || '').toUpperCase().replace(/[ -]/g, '');
        if (!/^[A-Z0-9]{6,48}$/.test(id) || !site) return '';
        if (site === carriers.get('evri') && id.length === 16)
            return 'https://www.evri.com/track/parcel/' + id + '/details';
        if (site === carriers.get('royalmail')) return site + '#/tracking-results/' + id;
        return site;
    }
    function copyButton(label, value) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'btn btn-xs btn-default light';
        button.style.cssText = 'font-size:12px;padding:3px 7px;white-space:nowrap';
        button.textContent = label;
        button.onclick = async () => {
            try {
                await navigator.clipboard.writeText(value);
                button.textContent = 'Copied';
                setTimeout(()=>button.textContent=label,1800);
            } catch {
                window.prompt(label,value);
            }
        };
        return button;
    }
    function link(href, label, title) {
        const a = document.createElement('a');
        a.href = href;
        a.textContent = label + ' ↗';
        a.rel = 'noopener noreferrer';
        a.target = '_blank';
        a.title = title;
        a.style.cssText = 'font-size:12px;font-weight:600;color:var(--primary-color,#6544bb);text-decoration:underline;white-space:nowrap';
        return a;
    }
    function mount(container, carrier, number) {
        if (!container || !number) return;
        const group = document.createElement('span');
        group.className = 'c360-parcel';
        group.style.cssText = 'display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:5px 0;min-width:170px';
        const href = url(carrier,number);
        const site = website(carrier);
        if (href && href !== site) {
            group.append(link(href,'Track parcel','Open this parcel on the courier website'));
        }
        group.append(copyButton('Copy number',String(number).trim()));
        if (site) {
            const form = link(site,new URL(site).hostname.replace(/^www[.]/,''),'Open '+carrier+' and paste the tracking number');
            form.style.flexBasis = '100%';
            group.append(form,copyButton('Copy link',href || site));
        }
        container.append(group);
    }
    return {url, website, mount};
})();
