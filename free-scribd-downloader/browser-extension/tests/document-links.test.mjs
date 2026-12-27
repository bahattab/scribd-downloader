import test from 'node:test';
import assert from 'node:assert/strict';
import {publicReference,validatePublicFile} from '../document-links.mjs';
test('public document, presentation, embed and podcast reference routing',()=>{
  assert.equal(publicReference('https://www.scribd.com/embeds/123/content'),'https://www.scribd.com/document/123');
  assert.equal(publicReference('https://www.scribd.com/presentation/123/Title?utm_source=test'),'https://www.scribd.com/presentation/123/Title');
  assert.equal(publicReference('https://www.slideshare.net/slideshow/title/123'),'https://www.slideshare.net/slideshow/title/123');
  assert.equal(publicReference('https://www.everand.com/listen/podcast/123'),'https://www.everand.com/listen/podcast/123');
  for(const u of ['https://www.scribd.com/document/123?token=secret','https://www.scribd.com/preview/123','https://www.everand.com/book/123','https://www.scribd.com.evil.org/doc/123'])assert.equal(publicReference(u),null);
});
test('public image and file links only, no restricted redirects or credentials',()=>{
  for(const u of ['https://publisher.org/pages/a.png','https://publisher.org/page2.jpg','https://publisher.org/download/paper.pdf'])assert.equal(validatePublicFile(u),u);
  for(const u of ['https://scribdassets.com/a.png','https://cdn.slideshare.net/a.jpg','https://publisher.org/preview/a.jpg','https://publisher.org/x.jpg?token=secret','https://127.0.0.1/a.png','https://user:pass@publisher.org/a.png','https://publisher.org/a.html'])assert.equal(validatePublicFile(u),null);
});
