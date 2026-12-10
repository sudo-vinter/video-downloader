(() => {
  const seen = new Set(), segment = /\.(ts|m4s|aac|key)(\?|$)/i;
  const subFile = /\.(vtt|srt|ass)(\?|$)/i;
  const report = (u, kind, label = '') => {
    try { u = new URL(u, location.href).href } catch (e) { return }
    if (kind !== 'sub' && subFile.test(u)) kind = 'sub';
    if (!u.startsWith('http') || seen.has(u + label) || seen.size > 90) return;
    seen.add(u + label); console.debug('__vd__' + JSON.stringify([u, kind, location.href, label]));
  };
  setInterval(() => document.querySelectorAll('track[src]').forEach(t => {
    if (['subtitles', 'captions', ''].includes(t.getAttribute('kind') || ''))
      report(t.src, 'sub', t.srclang || t.label || '');
  }), 1500);
  const byType = (u, type) => {
    type = (type || '').toLowerCase();
    if (type.includes('text/vtt') || subFile.test(u)) report(u, 'sub');
    else if (type.includes('mpegurl')) report(u, 'hls');
    else if (type.includes('dash+xml')) report(u, 'dash');
    else if (/^(video|audio)\//.test(type) && !/mp2t|iso\.segment/.test(type) && !segment.test(u)) report(u, 'file');
  };
  const byBody = (u, head) => {
    if (head.startsWith('WEBVTT') && !head.includes('#xywh=')) report(u, 'sub');
    else if (head.startsWith('#EXTM3U')) report(u, 'hls');
    else if (head.includes('<MPD')) report(u, 'dash');
  };
  const realFetch = window.fetch;
  if (realFetch) window.fetch = function (...a) {
    return realFetch.apply(this, a).then(r => {
      const type = r.headers.get('content-type') || '', size = +r.headers.get('content-length') || 0;
      byType(r.url, type);
      if (/text|octet|json|^$/.test(type) && size < 2e6 && !segment.test(r.url))
        r.clone().text().then(t => byBody(r.url, t.slice(0, 600))).catch(() => {});
      return r;
    });
  };
  const open = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (...a) {
    this.addEventListener('load', () => {
      const u = this.responseURL;
      byType(u, this.getResponseHeader('content-type'));
      if (this.responseType === '' || this.responseType === 'text') byBody(u, this.responseText.slice(0, 600));
      else if (this.responseType === 'arraybuffer' && this.response)
        byBody(u, new TextDecoder().decode(this.response.slice(0, 600)));
    });
    return open.apply(this, a);
  };
  for (const name of ['loadstart', 'play']) document.addEventListener(name, e => {
    const src = e.target.currentSrc || '';
    if (src && !segment.test(src)) report(src, /\.m3u8/i.test(src) ? 'hls' : 'file');
  }, true);
})();
