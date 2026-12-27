frappe.commerceTone = value => {
    const text = String(value || '').toLowerCase();
    if (/cancel|reject|exception|expired|fail|overdue|error/.test(text)) return 'red';
    if (/open$|unpaid|not printed|partial|delay|return|review$|needs|pending|due|on hold/.test(text)) return 'amber';
    if (/resolved|complete|^paid$|^printed$|delivered|reviewed|approve|submitted/.test(text)) return 'green';
    if (/draft|transit|out for delivery|invoice|payment|billing|ready/.test(text)) return 'blue';
    return 'plum';
};
frappe.commerceBadge = value => $('<span class="co-badge">')
    .attr('data-tone',frappe.commerceTone(value)).text(value || '—');
