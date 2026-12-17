/* One space between words, the most (idg-nb7, 13 December 2026, Adam: "one space between words should be the
   maximum"). The page's one rule for what a person writes, held here once for every field of every screen of the
   family (the server's is family/spaces.py), kept narrow so it never fights ordinary editing: a space typed with a
   space just before the caret and nothing selected is ignored, and text that goes in whole (a paste, a drop, a
   dictation) is put in with its runs of spaces closed up, through the editing API so Undo keeps working. The field's
   value is never assigned, so nothing the person did not type is touched, a deletion is never second-guessed and old
   double spaces already in a field stay until that field is written. A space typed before a space, or over a
   selection, goes in as ever. A run of spaces at the start of a line is closed up like any other (the server's `lines`
   does the same, so an indented list keeps one space of indent); no-break spaces and tabs are left as they are. A field whose text is
   the source or a thing searched for, or is not words at all, keeps what is typed: the transcript's editor, Find and
   Find and replace, searches, a path or address, a key, an AI's prompt, a number, an email (SPACES_KEEP, or
   `data-spaces="keep"` on a field or its box). */
(function () {
  'use strict';
  const SPACES_KEEP = '[data-spaces="keep"], .find-input, .turn-edit-box, #search-text, #set-prompt, #bench-prior, #bench-text, '
    + '.add-typed, .hj-pick, .np-folder, .wt-path, #create-out, #set-address, #set-key, #wt-rs-folder, input[type="search"], '
    + '#sfa-prompt, .sfs-hand-q, .sfs-terms, .dbs-key, .dbs-key-field, .sf-fc-key, .zot-key';
  const PLAIN = /^(text|)$/;
  const RUN = / {2,}/g;

  function applies(el) {
    if (!el || el.nodeType !== 1) return false;
    if (el.closest && el.closest(SPACES_KEEP)) return false;
    if (el.tagName === 'TEXTAREA') return true;
    if (el.tagName === 'INPUT') return PLAIN.test(el.type || '');
    return !!el.isContentEditable;
  }

  const isField = (el) => el.tagName === 'TEXTAREA' || el.tagName === 'INPUT';

  // the characters either side of what the next typing replaces
  function around(el) {
    if (isField(el)) {
      const v = el.value || '';
      const a = el.selectionStart == null ? v.length : el.selectionStart;
      const b = el.selectionEnd == null ? a : el.selectionEnd;
      return { before: v.charAt(a - 1), after: v.charAt(b), selected: a !== b };
    }
    const sel = window.getSelection && window.getSelection();
    if (!sel || !sel.rangeCount) return { before: '', after: '', selected: false };
    const r = sel.getRangeAt(0);
    const ch = (node, off, back) => {
      if (!node || node.nodeType !== 3) return '';
      return (node.nodeValue || '').charAt(back ? off - 1 : off);
    };
    return { before: ch(r.startContainer, r.startOffset, true), after: ch(r.endContainer, r.endOffset, false), selected: !r.collapsed };
  }

  // a run of spaces one space, and no space at the start where one stands just before the caret
  function clean(text, ctx) {
    let s = String(text).replace(RUN, ' ');
    if (!ctx.selected && ctx.before === ' ' && s.charAt(0) === ' ') s = s.slice(1);
    return s;
  }

  function put(el, text) {
    if (!text) return;
    if (document.execCommand && document.execCommand('insertText', false, text)) return;
    if (isField(el) && el.setRangeText) {
      el.setRangeText(text, el.selectionStart, el.selectionEnd, 'end');
      el.dispatchEvent(new Event('input', { bubbles: true }));
    }
  }

  // what goes in: a space after a space is dropped, and any text that goes in whole (a paste, a drop, a dictation or a
  // keyboard's own correction, a script's insertText) is closed up first and put in as one insertion, so the undo is one
  document.addEventListener('beforeinput', (e) => {
    const el = e.target;
    const type = e.inputType || '';
    if (e.isComposing || type.indexOf('insert') !== 0 || type === 'insertCompositionText' || !applies(el)) return;
    const raw = e.dataTransfer ? e.dataTransfer.getData('text/plain') : e.data;
    if (typeof raw !== 'string' || !raw) return;
    const c = around(el);
    if (raw === ' ') {
      if (!c.selected && c.before === ' ') e.preventDefault();
      return;
    }
    const text = clean(raw, c);
    if (text === raw) return;
    e.preventDefault();
    put(el, text);
  }, true);

  window.idiographSpaces = { clean: (t) => String(t == null ? '' : t).replace(RUN, ' ') };
})();
