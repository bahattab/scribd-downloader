import test from 'node:test';
import assert from 'node:assert/strict';
import {parsePairingCode,validateSearchUrl,buildPayload,sendSnapshot} from '../protocol.mjs';

const token = 'a'.repeat(43), code = `FSD1:58975:${token}`;
const pageUrl = 'https://www.everand.com/search?query=Science%20Vs&content_type=podcasts';
const ready = {status:'ready',pageUrl,cards:[{title:'Science Vs',url:'https://www.everand.com/podcast-show/123/Science-Vs'}],paginationText:'1 - 40 of 500 results',hasNextPage:true};
const empty = {status:'empty',pageUrl,cards:[],paginationText:'0 results',hasNextPage:false};

test('pairing token and port validated', () => {
    assert.deepEqual(parsePairingCode('  '+code+'  '),{port:58975,token});
    for (const value of ['FSD1:12:'+token,'FSD1:65536:'+token,'FSD1:058975:'+token,'FSD1:1234:'+token+'=','FSD1:1234:'+token.slice(1),'FSD1:1234:'+token.replace('a','/'),null]) assert.throws(()=>parsePairingCode(value));
});

test('only supported public anonymous search URL is accepted', () => {
    assert.ok(validateSearchUrl(pageUrl));
    assert.ok(validateSearchUrl(pageUrl+'&page=2&ct_lang=0&filters=%7B%22language%22%3A%5B%220%22%5D%7D'));
    for (const value of [pageUrl+'&page=0',pageUrl+'&page=1001',pageUrl+'&page=01',pageUrl+'&page=2&page=3',pageUrl+'&utm_id=x',pageUrl+'&ct_lang=0',pageUrl+'&filters=%7B%7D',pageUrl+'&ct_lang=1&filters=%7B%22language%22%3A%5B%220%22%5D%7D',pageUrl+'#foo',pageUrl.replace('https:','http:'),pageUrl.replace('www.everand.com','www.everand.com.evil.org'),pageUrl.replace('www.everand.com','test@www.everand.com'),pageUrl.replace('podcasts','documents'),pageUrl.replace('/search?','/private?'),pageUrl.replace('Science%20Vs','https%3A%2F%2Fwww.example.com'),pageUrl.replace('Science%20Vs','a%20%20b')]) assert.equal(validateSearchUrl(value),false,value);
});

test('wire payload includes only public card fields, pagination and one-use token', () => {
    const submitted = {...ready, privateBody:'bad', cookies:'bad',cards:[{...ready.cards[0],cookies:'bad'}]};
    assert.deepEqual(JSON.parse(buildPayload(parsePairingCode(code),submitted,pageUrl)),{token,pageUrl,cards:ready.cards,paginationText:ready.paginationText,hasNextPage:true});
    const payload = JSON.parse(buildPayload(parsePairingCode(code),empty,pageUrl));
    assert.deepEqual(payload.cards,[]);
    assert.equal(payload.hasNextPage,false);
});

test('blocked, pending and ambiguous snapshots do not produce wire payload', () => {
    for (const value of [{...ready,status:'challenge'},{...ready,status:'pending'},{...ready,status:'invalid'},{...ready,cards:[]},{...empty,paginationText:''},{...empty,hasNextPage:true},{...ready,cards:[{title:'x',url:'https://www.everand.com/private/123'}]},{...ready,cards:[{title:'x',url:'https://www.everand.com/podcast/123?auth=secret'}]},{...ready,cards:[{title:'x',url:'https://www.everand.com/podcast/123#secret'}]},{...ready,cards:[{title:'x'.repeat(501),url:'https://www.everand.com/podcast/123'}]},{...ready,paginationText:'arbitrary text'},{...ready,hasNextPage:'true'},{...ready,cards:Array(101).fill(ready.cards[0])}]) assert.throws(()=>buildPayload(parsePairingCode(code),value,pageUrl));
    assert.throws(()=>buildPayload(parsePairingCode(code),ready,pageUrl+'&page=2'));
});

test('only explicit literal-localhost POST; no redirect, credentials or cache', async () => {
    let count = 0;
    const fakeFetch = async (url,options) => {
        count++;
        assert.equal(url,'http://127.0.0.1:58975/api/browser-handoff');
        assert.equal(options.method,'POST');
        assert.equal(options.credentials,'omit');
        assert.equal(options.redirect,'error');
        assert.equal(options.cache,'no-store');
        assert.deepEqual(options.headers, {'Content-Type':'application/json'});
        assert.equal(JSON.parse(options.body).token,token);
        return {ok:true,status:200};
    };
    assert.equal(await sendSnapshot(parsePairingCode(code),ready,pageUrl,fakeFetch),true);
    assert.equal(count,1);
    await assert.rejects(sendSnapshot(parsePairingCode(code),{...ready,status:'challenge'},pageUrl,fakeFetch));
    await assert.rejects(sendSnapshot({port:12,token},ready,pageUrl,fakeFetch));
    assert.equal(count,1);
    await assert.rejects(sendSnapshot(parsePairingCode(code),ready,pageUrl,async()=>({ok:false,status:410})));
});
