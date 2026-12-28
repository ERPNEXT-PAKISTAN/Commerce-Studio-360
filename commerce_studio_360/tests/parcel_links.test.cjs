const assert = require('node:assert/strict');
const test = require('node:test');
global.window = {};
require('../public/js/parcel_links.js');
const {url} = window.CommerceParcel;

test('Evri and Royal Mail use only compact tracking references', () => {
    assert.equal(url('EVRI','H-1234-A-123456789-0'),'https://www.evri.com/track/parcel/H1234A1234567890/details');
    assert.equal(url('Royal Mail','AB 1234 5678 9GB'),'https://www.royalmail.com/track-your-item#/tracking-results/AB123456789GB');
});
test('Unrecognised carriers and unsafe references have no external link', () => {
    for (const name of ['unknown','https://example.org','constructor','__proto__',null])
        assert.equal(url(name,'AB123456789GB'),'');
    for (const number of ['../outside','?redirect=x','AB#1234567','',null])
        assert.equal(url('Royal Mail',number),'');
});
test('Other couriers open an official form without sharing a reference', () => {
    for(const name of ['DPD UK','UPS','FedEx','DHL Express']){
        const link = new URL(url(name,'0000123456'));
        assert.equal(link.protocol,'https:');
        assert.ok(!link.href.includes('0000123456'));
    }
});

test('Manual tracking pages omit the parcel reference and stay on official hosts', () => {
    const {website} = window.CommerceParcel;
    assert.equal(website('Royal Mail'), 'https://www.royalmail.com/track-your-item');
    assert.equal(website('Evri'), 'https://www.evri.com/track-a-parcel');
    assert.equal(website('unknown'), '');
    assert.equal(website('evri.com.evil.test'), '');
});
