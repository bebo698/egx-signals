/* الموقع بيقرا ملفات JSON بس — مفيش أي حساب بورصة هنا. */
(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var SESSION_DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu'];

  function el(tag, cls, txt) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (txt != null) e.textContent = txt;
    return e;
  }
  function n(v, d) {
    if (v == null || v === '' || isNaN(v)) return '—';
    d = d == null ? 2 : d;
    return Number(v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function ltr(txt) {
    var sp = document.createElement('span');
    sp.setAttribute('dir', 'ltr');
    sp.style.unicodeBidi = 'isolate';
    sp.textContent = txt;
    return sp;
  }
  function rich(host, text) {
    host.textContent = '';
    if (text == null) return;
    var parts = String(text).split(/([\u0600-\u06FF][\u0600-\u06FF\s\u060C\u061B:()]*)/);
    parts.forEach(function (p) {
      if (!p) return;
      if (/[\u0600-\u06FF]/.test(p)) { host.appendChild(document.createTextNode(p)); return; }
      var t = p.replace(/^\s+|\s+$/g, '');
      var lead = p.match(/^\s*/)[0], trail = p.match(/\s*$/)[0];
      if (!t) { host.appendChild(document.createTextNode(p)); return; }
      if (lead) host.appendChild(document.createTextNode(lead));
      host.appendChild(ltr(t));
      if (trail) host.appendChild(document.createTextNode(trail));
    });
  }
  function mixed(host, parts) {
    host.textContent = '';
    parts.forEach(function (p) {
      host.appendChild(typeof p === 'string' ? document.createTextNode(p) : ltr(p.t));
    });
  }
  function px(v) { return v == null ? '—' : n(v, Math.abs(v) >= 10 ? 2 : 3); }
  function i(v) { return v == null ? '—' : Number(v).toLocaleString('en-US'); }
  function pct(v, d) { return v == null ? '—' : (v > 0 ? '+' : '') + n(v, d == null ? 2 : d) + '%'; }
  function cairoNow() {
    var parts = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Africa/Cairo', year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', weekday: 'short', hour12: false
    }).formatToParts(new Date());
    var g = function (k) { return (parts.find(function (p) { return p.type === k; }) || {}).value; };
    return { date: g('year') + '-' + g('month') + '-' + g('day'), hh: +g('hour'), mm: +g('minute'), wd: g('weekday') };
  }
  /* كل الداتا بتيجي من ريبو الداتا العام — مش من ريبو الموقع.
     عشان كده commit الداتا مش بيعمل build على Vercel. */
  var DATA_BASE = '';  /* ريبو الداتا لسه فاضي — الموقع بيقرا من data/ المحلي لحد ما الداتا تتنشر فعلاً */
  function assetUrl(path) {
    if (!path) return path;
    if (DATA_BASE && path.indexOf('data/') === 0) return DATA_BASE + path.slice(5);
    return path;
  }
  function getJSON(path) {
    var url = assetUrl(path);
    var bust = function (u) { return u + (u.indexOf('?') >= 0 ? '&' : '?') + 't=' + Date.now(); };
    return fetch(bust(url), { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .catch(function () { return null; })
      .then(function (d) {
        if (d != null) return d;
        if (url === path) return null;
        /* لو ريبو الداتا لسه مفيش، ارجع لنسخة الموقع */
        return fetch(bust(path), { cache: 'no-store' })
          .then(function (r) { return r.ok ? r.json() : null; })
          .catch(function () { return null; });
      });
  }

  /* ---------- حالة البيانات ---------- */
  function freshness(sig) {
    var now = cairoNow(), mins = now.hh * 60 + now.mm, isSess = SESSION_DAYS.indexOf(now.wd) >= 0;
    if (!sig) return { level: 'bad', text: 'ملف النتيجة مش موجود' };
    if (sig.state !== 'ok') {
      var why = sig.stale_reason || '';
      var dd = (sig.last_good && sig.last_good.data_date) || sig.data_date;
      var head = 'بيانات النهاردة مش متاحة';
      if (dd && why.indexOf(dd) === -1) head += ' — آخر تحديث: ' + dd;
      return { level: 'bad', text: why ? head + ' · ' + why : head };
    }
    if (sig.data_date !== now.date) {
      if (isSess && mins >= 15 * 60) {
        return { level: 'bad', text: 'بيانات النهاردة مش متاحة — آخر تحديث: ' + sig.data_date };
      }
      return { level: 'warn', text: 'آخر جلسة متاحة: ' + sig.data_date + ' (لسه مفيش جلسة أحدث)' };
    }
    return { level: 'ok', text: 'محدّث' };
  }

  function paintStatus(sig, live) {
    var st = $('status'), txt = $('status-text');
    st.className = 'status';
    var f = freshness(sig);
    if (live && live.session_open && live.state === 'ok' && f.level === 'ok') {
      st.classList.add('live'); rich(txt, 'الجلسة مفتوحة · تحديث كل ١٥ دقيقة'); return;
    }
    if (f.level === 'ok') { txt.textContent = 'محدّث'; return; }
    st.classList.add('warn'); txt.textContent = f.level === 'bad' ? 'بيانات ناقصة' : 'آخر جلسة';
    var b = $('banner');
    b.hidden = false;
    b.className = 'banner' + (f.level === 'bad' ? ' bad' : '');
    rich(b, f.text);
  }

  /* ---------- الواجهة ---------- */
  /* ---------- شريط اليوم/آخر تحديث: القيم من ملف البيانات، مش من ساعة المتصفح ---------- */
  function arTime(hhmmStr) {
    var m = String(hhmmStr || '').match(/([0-9]{1,2}):([0-9]{2})/);
    if (!m) return '';
    var h = +m[1], mi = m[2], suf = h >= 12 ? 'م' : 'ص';
    var h12 = h % 12; if (!h12) h12 = 12;
    return h12 + ':' + mi + ' ' + suf;
  }
  function weekdayAr(iso) {
    if (!iso) return '';
    var d = new Date(iso + 'T00:00:00Z');
    if (isNaN(d)) return '';
    return new Intl.DateTimeFormat('ar-EG', { weekday: 'long', timeZone: 'UTC' }).format(d);
  }
  function renderTopBar(sig, live) {
    var box = $('topbar'); if (!box) return;
    box.innerHTML = '';
    function item(lab, val, cls) {
      var sp = el('span', 'tb-item' + (cls ? ' ' + cls : ''));
      sp.appendChild(el('span', 'tb-lab', lab + ' '));
      sp.appendChild(el('b', null, val));
      box.appendChild(sp);
    }
    var dd = (sig && sig.data_date) || (sig && sig.analysis && sig.analysis.date) || null;
    if (dd) item('اليوم:', weekdayAr(dd) + ' ' + arabicDate(dd));
    else item('اليوم:', 'تاريخ الجلسة مش في الملف', 'warn');
    var gen = (sig && sig.generated_at_cairo) || null;
    if (gen) {
      var gp = String(gen).split(' ');
      item('آخر تحديث للبيانات:', (gp[1] ? arTime(gp[1]) : '') + (gp[0] ? ' · ' + gp[0] : ''));
    } else {
      item('آخر تحديث للبيانات:', 'مش متاح', 'warn');
    }
    var stamp = (live && live.data_stamp_cairo) || (sig && sig.data_stamp_cairo) || null;
    if (stamp) {
      var sp2 = String(stamp).split(' ');
      item('آخر سعر من المصدر:', (sp2[1] ? arTime(sp2[1]) : '') + (sp2[0] ? ' · ' + sp2[0] : ''));
    }
    if (live && live.state && live.state !== 'ok') item('مصدر السعر:', 'مش راد — آخر رقم معروض بتاريخه', 'warn');
  }

  function renderHero(sig) {
    var cfg = (sig.engine && sig.engine.config) || {};
    var h = cfg.hero || {}, m = cfg.measured || {};
    var planR = m.planning_r;
    var perYear = (sig.stats && sig.stats.per_year != null) ? sig.stats.per_year : m.signals_per_year;
    var rYear = (planR != null && perYear != null) ? planR * perYear : null;
    $('hero-r').textContent = planR != null ? n(planR, 2) + 'R' : '—';
    if (rYear != null) {
      rich($('hero-line'), n(rYear, 0) + 'R في السنة · ' + (h.annual_at_1pct || '—') + ' سنويًا بمخاطرة 1%');
    } else {
      rich($('hero-line'), 'التوقع المحافظ للصفقة الواحدة · عدد الإشارات في السنة تحت المراجعة');
    }
    rich($('hero-note'), h.note || '');
    var cov = cfg.coverage || {};
    if (cov.verified != null) {
      rich($('coverage'), cov.verified + ' من ' + cov.universe + ' سهم متحققين · ' + arabicDate(covDate(sig)));
    }
    var lg = sig.last_good;
    var staleNow = sig.state !== 'ok';
    $('upd-time').textContent = (staleNow && lg && lg.generated_at_cairo) ? lg.generated_at_cairo : (sig.generated_at_cairo || '—');
    var meta = [];
    var stamp = (staleNow && lg && lg.data_stamp_cairo) ? lg.data_stamp_cairo : sig.data_stamp_cairo;
    if (stamp) meta.push('بيانات الجلسة: ' + stamp);
    var src = (staleNow && lg && lg.source) ? lg.source : sig.source;
    if (src) meta.push('المصدر: ' + src);
    if (staleNow && sig.generated_at_cairo) meta.push('آخر محاولة: ' + sig.generated_at_cairo);
    rich($('upd-meta'), meta.join(' · '));
    var live = window.__live;
    var sigs = (staleNow && lg && lg.signals) ? lg.signals : (sig.signals || []);
    $('sess-state').textContent = sigs.length ? String(sigs.length) : '0';
    var cls = sig.classification || {};
    var sm = [];
    sm.push('إشارة على النمط المؤهل');
    if (cls.total) sm.push('من ' + cls.total + ' سهم في التصنيف');
    if (live && live.session_open) sm.push('الجلسة مفتوحة دلوقتي');
    rich($('sess-meta'), sm.join(' · '));
  }

  /* تاريخ سطر التغطية: من card_rows.json (نفس مصدر الكارت) — مش من cfg.as_of المكتوب */
  function covDate(sig) {
    if (window.__card_date) return window.__card_date;
    if (sig && sig.data_date) return sig.data_date;
    var cfg = (sig && sig.engine && sig.engine.config) || {};
    return cfg.as_of || null;
  }

  function arabicDate(iso) {
    if (!iso) return '';
    var d = new Date(iso + 'T00:00:00Z');
    if (isNaN(d)) return iso;
    return new Intl.DateTimeFormat('ar-EG', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(d);
  }

  function renderRule(cfg) {
    var r = (cfg && cfg.pattern_rule) || {};
    $('rule-name').textContent = r.name || '—';
    var ol = $('rule-conditions'); ol.innerHTML = '';
    (r.conditions || []).forEach(function (c) { ol.appendChild(el('li', null, c)); });
    var ul = $('rule-filters'); ul.innerHTML = '';
    (r.exec_filters || []).forEach(function (c) { ul.appendChild(el('li', null, c)); });
    var ex = $('rule-exec'); ex.innerHTML = '';
    (r.execution || []).forEach(function (t) {
      var k = t.split('،')[0].split(':')[0], v = t.slice(t.indexOf(':') + 1).trim();
      var d = el('div');
      d.appendChild(el('b', null, k));
      d.appendChild(document.createTextNode(v || t));
      ex.appendChild(d);
    });
  }

  function renderBucketList(host, list, kind) {
    var t = el('table', 'tbl bkt');
    t.innerHTML = '<thead><tr><th>السهم</th><th>الاسم</th><th>إغلاق</th><th>آخر سعر</th>' +
      (kind === 'excluded' ? '<th>الفلاتر اللي قصّته</th>' : '<th>السبب</th>') + '</tr></thead>';
    var tb = el('tbody');
    list.forEach(function (x) {
      var tr = el('tr');
      var tc = el('td', 'num');
      tc.appendChild(document.createTextNode(x.ticker));
      if (x.data_stale) {
        var sp = el('span', 'pill stale', 'شمعة ٢٨ ديسمبر');
        tc.appendChild(document.createTextNode(' '));
        tc.appendChild(sp);
      }
      tr.appendChild(tc);
      tr.appendChild(el('td', 'name', x.name || '—'));
      tr.appendChild(el('td', 'num', px(x.close)));
      tr.appendChild(liveCell(x.ticker));
      var rc = el('td', 'reason');
      if (kind === 'excluded' && (x.failed_filters || []).length) {
        var bits = (x.failed_filters || []).map(function (f) {
          return { liquidity_20d: 'سيولة ٢٠ج', flow: 'flow', close_in_lower_half: 'الإغلاق في النصف السفلي' }[f] || f;
        });
        rc.appendChild(el('b', null, bits.join(' + ')));
        rc.appendChild(document.createElement('br'));
      }
      rich(rc, x.reason_ar || '—');
      tr.appendChild(rc);
      tb.appendChild(tr);
    });
    t.appendChild(tb);
    host.appendChild(t);
  }

  function renderClass(sig) {
    var sec = $('cls-card'), box = $('buckets'), note = $('cls-note');
    var cls = sig.classification;
    if (!cls || cls.total == null) {
      // مفيش تصنيف في ملف التحليل = مفيش بانل. مش بنعدّ حاجة بنفسنا.
      if (sec) sec.hidden = true;
      return;
    }
    if (sec) sec.hidden = false;
    var defs = [
      ['qualified', 'دخول النمط المؤهل', 'entry'],
      ['watch', 'مراقبة', 'watch'],
      ['no_pattern', 'بلا نمط', 'none'],
      ['excluded', 'ممنوع', 'ban']
    ];
    box.innerHTML = '';
    var total = 0;
    defs.forEach(function (d) {
      var b = cls[d[0]] || (d[0] === 'excluded' ? (cls.blocked || {}) : {});
      var v = b.count || 0;
      total += v;
      var list = (cls.lists || {})[d[0]] || [];
      var cell = el('div', 'bucket ' + d[2] + (list.length ? ' has-list' : ''));
      cell.appendChild(el('div', 'k', d[1]));
      cell.appendChild(el('span', 'n', String(v)));
      if (b.rule) cell.appendChild(el('span', 'd', b.rule));
      if (list.length) {
        var tog = el('button', 'bucket-open');
        tog.type = 'button';
        tog.appendChild(el('span', 'arw2', '▾'));
        tog.appendChild(document.createTextNode(' الأسهم (' + list.length + ')'));
        var host = el('div', 'bucket-list');
        host.hidden = true;
        tog.addEventListener('click', function () {
          var open = host.hidden;
          host.hidden = !open;
          cell.classList.toggle('open', open);
          tog.querySelector('.arw2').style.transform = open ? 'rotate(180deg)' : '';
          if (open && !host.childNodes.length) renderBucketList(host, list, d[0]);
        });
        cell.appendChild(tog);
        cell.appendChild(host);
      }
      box.appendChild(cell);
    });
    $('cls-total').textContent = '— ' + cls.total + ' سهم';
    var parts = [];
    var fn = sig.funnel || {};
    if (fn.universe != null && fn.with_today_bar != null && !fn.reconciliation_ar) {
      parts.push('السوق ' + i(fn.universe) + ' سهم · مستثنى بقرارك ' + i(fn.outside_universe) +
        ' · داخل التصنيف ' + i(fn.classified) + ' = ' + i((cls.qualified || {}).count) + ' + ' +
        i((cls.watch || {}).count) + ' + ' + i((cls.no_pattern || {}).count) + ' + ' + i((cls.excluded || {}).count) +
        ' · شمعة النهاردة عند ' + i(fn.with_today_bar) + ' والباقي ' + i(fn.classified - fn.with_today_bar) + ' على شمعة ٢٨ ديسمبر');
    }
    if (fn.reconciliation_ar) parts.push(fn.reconciliation_ar + ' · شمعة النهاردة عند ' + i(fn.with_today_bar) + ' من ' + i(fn.classified));
    if (cls.note) parts.push(cls.note);
    parts.push('المجموع ' + total + ' من ' + cls.total + '. الأرقام دي جاية من ملف التحليل زي أي رقم تاني على الموقع.');
    rich(note, parts.join(' · '));
  }

  var ACTIVE_PROFILE = 'base_2r';

  var V7 = null;

  function profileList(sig) { return (sig && sig.profiles) || []; }

  function activeProfile(sig) {
    var l = profileList(sig);
    for (var i = 0; i < l.length; i++) if (l[i].id === ACTIVE_PROFILE) return l[i];
    return l[0] || null;
  }

  function renderProfiles(sig) {
    var tabs = $('profile-tabs'), body = $('profile-body');
    if (!tabs || !body) return;
    tabs.innerHTML = ''; body.innerHTML = '';
    var list = profileList(sig);
    var tg = sig.target || {};
    var te = $('sig-target'), se2 = $('sig-bar'), sd = $('sig-date');
    if (te) te.textContent = tg.target_session_label_ar || '';
    if (se2) rich(se2, tg.bar_date_label_ar || '');
    if (sd) sd.textContent = '';
    var strip = $('sig-stale');
    if (strip) {
      if (tg.target_session_stale) {
        strip.hidden = false;
        rich(strip, 'البيانات متأخرة ' + (tg.sessions_late != null ? tg.sessions_late + ' جلسة' : '') +
          ' — الجلسة المستهدفة (' + (tg.target_session || '') + ') عدّت والملف لسه على شمعة ' + (tg.bar_date || '') + '.');
      } else {
        strip.hidden = true;
      }
    }
    if (!list.length) {
      var e = el('div', 'empty');
      e.appendChild(el('b', null, 'ملف التحليل لسه مافيهوش إعدادات.'));
      e.appendChild(document.createTextNode(' أول ما تنزل، السكشنات هتظهر هنا — الموقع مش بيبني إعداد من عنده.'));
      body.appendChild(e);
      return;
    }
    var act = activeProfile(sig);
    list.forEach(function (p) {
      var b = el('button', 'tab' + (act && p.id === act.id ? ' on' : ''), p.name_ar || p.id);
      b.type = 'button';
      b.addEventListener('click', function () {
        ACTIVE_PROFILE = p.id;
        renderProfiles(sig);
        renderCalc(sig);
      });
      tabs.appendChild(b);
    });
    if (!act) return;

    // التحذير فوق الأسهم — مش في هامش
    if (act.caveat_ar) {
      var cav = el('div', 'notice caveat');
      rich(cav, act.caveat_ar);
      body.appendChild(cav);
    }

    var st = act.stats || {};
    var line = el('div', 'prof-stats');
    function stat(k, v) {
      var c = el('div', 'ps');
      c.appendChild(el('b', null, v));
      c.appendChild(el('span', null, k));
      line.appendChild(c);
    }
    stat('نسبة الوصول للهدف', st.win_pct == null ? '—' : n(st.win_pct, 1) + '%');
    stat('عدد الصفقات المقاسة', st.signals == null ? '—' : i(st.signals));
    stat('التوقع المقيس', st.expectancy_R == null ? '—' : n(st.expectancy_R, 3) + 'R');
    stat('إشارات في السنة', st.per_year == null ? '—' : i(st.per_year));
    stat('قيمة t', st.t == null ? '—' : n(st.t, 2));
    stat('الهدف', act.target_R == null ? '—' : n(act.target_R, 1) + 'R');
    body.appendChild(line);

    var sigs = act.signals || [];
    if (!sigs.length) {
      var emp = el('div', 'empty');
      emp.appendChild(el('b', null, 'مفيش سهم في الإعداد ده في الجلسة دي.'));
      if (st.last_signal) emp.appendChild(document.createTextNode(' آخر إشارة: ' + arabicDate(st.last_signal) + '.'));
      emp.appendChild(document.createTextNode(' ده طبيعي — الإعداد ده بيفضل فاضي فترات.'));
      body.appendChild(emp);
      return;
    }
    var hasRes = sigs.some(function (x) { return x.resistance != null; });
    var ncol = 9 + (hasRes ? 2 : 0);
    var t = el('table', 'tbl');
    t.innerHTML = '<thead><tr><th>السهم</th><th>الاسم</th><th>إغلاق</th><th>آخر سعر</th><th>دخول</th><th>وقف</th><th>هدف</th>' +
      (hasRes ? '<th>المقاومة فوقه</th><th>الإبطال</th>' : '') +
      '<th>مخاطرة</th><th>البيانات</th></tr></thead>';
    var tb = el('tbody');
    sigs.forEach(function (s) {
      var tr = el('tr');
      tr.appendChild(el('td', 'num', s.ticker));
      tr.appendChild(el('td', 'name', s.name));
      tr.appendChild(el('td', 'num', px(s.close)));
      tr.appendChild(liveCell(s.ticker));
      tr.appendChild(el('td', 'num', px(s.entry)));
      tr.appendChild(el('td', 'num', px(s.stop)));
      tr.appendChild(el('td', 'num', px(s.target)));
      if (hasRes) {
        tr.appendChild(el('td', 'num', s.resistance == null ? '—' : px(s.resistance)));
        tr.appendChild(el('td', 'fine', s.level == null ? '—' : 'إغلاق تحت ' + n(s.level, 3)));
      }
      var riskV = (s.risk != null) ? s.risk : act.stop_pct;
      tr.appendChild(el('td', 'num', riskV == null ? '—' : n(riskV, 1) + '%'));
      var tdd = el('td');
      if (s.provisional) tdd.appendChild(el('span', 'pill prov', 'أولية'));

      if (s.verified != null) {
        tdd.appendChild(document.createTextNode(' '));
        tdd.appendChild(el('span', 'pill ver', s.verified ? 'بيانات متحققة' : 'بيانات غير متحققة'));
      }
      tr.appendChild(tdd);
      tb.appendChild(tr);
      if (s.why) {
        var sr = el('tr', 'whyrow');
        var cell = el('td'); cell.colSpan = ncol;
        var w = el('div', 'why'); rich(w, s.why);
        cell.appendChild(w);
        if (s.resistance != null) {
          var rl = el('div', 'fine riskline');
          rich(rl, 'الوقف ' + (riskV == null ? '—' : n(riskV, 1) + '٪') +
            ' · المقاومة فوقه ' + (s.resistance_pct == null ? '' : n(s.resistance_pct, 1) + '٪ ') + 'عند ' + n(s.resistance, 3) +
            ' · الإبطال: إغلاق تحت ' + (s.level == null ? '—' : n(s.level, 3)));
          cell.appendChild(rl);
        }
        sr.appendChild(cell); tb.appendChild(sr);
      }
    });
    t.appendChild(tb);
    body.appendChild(t);
    rich($('sig-note'), 'كل الأرقام فوق منقولة زي ما هي من ملف التحليل (card_rows.json) — الموقع مش بيحسب دخول ولا وقف ولا هدف. الأرقام جنب كل نسبة هي عدد الصفقات اللي اتقاست عليها.');
  }

  /* ---------- عمود آخر سعر (من data/live.json — مفيش مصدر تاني) ---------- */
  function liveItem(ticker) {
    var l = window.__live;
    if (!l || !l.items) return null;
    for (var i = 0; i < l.items.length; i++) if (l.items[i].ticker === ticker) return l.items[i];
    return null;
  }
  function hhmm(stamp) {
    var m = String(stamp || '').match(/([0-9]{2}:[0-9]{2})/);
    return m ? m[1] : '';
  }
  function liveCell(ticker) {
    var td = el('td', 'num pxcell');
    var l = window.__live || {}, it = liveItem(ticker);
    var pv = it ? (it.last_price != null ? it.last_price : it.px) : null;
    if (pv == null) {
      td.appendChild(el('b', 'pxv', '—'));
      var s0 = el('span', 'pxmeta');
      var noBar = false;
      (V7 && V7.picks || []).forEach(function (x) { if (x.ticker === ticker && x.no_bar_today) noBar = true; });
      s0.textContent = noBar ? 'مفيش شمعة النهاردة' : ((l.state && l.state !== 'ok') ? 'المصدر مش راد' : 'لسه مفيش سعر');
      td.appendChild(s0);
      return td;
    }
    td.appendChild(el('b', 'pxv', px(pv)));
    var meta = el('span', 'pxmeta');
    var quoteAt = (it.last_price_at != null) ? it.last_price_at : null;
    var label = it.last_price_label_ar || ((l.price_stamp || {}).label_ar) || '';
    var when = quoteAt ? hhmm(quoteAt) : '';
    var kind = label;
    if (!quoteAt) { kind = 'وقت الاقتباس غير معروف'; td.classList.add('stalepx'); }
    else if (l.state && l.state !== 'ok') { kind = label + ' · مش متحدّث'; td.classList.add('stalepx'); }
    else if (l.session_open) {
      var q = String(quoteAt).split(' '), nowm = cairoNow(), mins = null;
      if (q[1]) { var hq = q[1].split(':'); mins = (nowm.hh * 60 + nowm.mm) - (+hq[0] * 60 + +hq[1]); }
      if (mins != null && mins > 60) { kind = label + ' · مش متحدّث'; td.classList.add('stalepx'); }
    }
    meta.textContent = when ? when + ' · ' + kind : kind;
    td.appendChild(meta);
    return td;
  }

  function renderLiveCard(live, sig) {
    var body = $('live-body'), meta = $('live-meta'), notice = $('live-notice');
    if (!body) return;
    rich(notice, 'النموذج بيحسب على إغلاق الجلسة. اللي تحت بيقارن السعر الحالي بمستوى الاختراق — فوقه ولا تحته. ده مش إشارة لحظية: الإشارة نفسها بتتأكد بعد الإغلاق بس، وبتنشر في تحديث اليوم.');
    body.innerHTML = '';
    var sigs = (sig && sig.signals) || [];
    if (!live) {
      body.appendChild(el('div', 'empty', 'بنجيب آخر سعر…'));
      rich(meta, '');
      return;
    }
    var items = (live.items || []).filter(function (it) {
      if (it.px == null) return false;
      return (it.kind || 'candidate') === 'candidate';
    });
    if (!items.length) {
      var e = el('div', 'empty');
      e.appendChild(el('b', null, live.state === 'ok' ? 'مفيش سعر حالي متاح للسهم/الأسهم دي.' : 'مصدر الأسعار مش راد دلوقتي.'));
      e.appendChild(document.createTextNode(' بنعرض الإغلاق ومستوى الاختراق من ملف التحليل، ومش بنخترع سعر.'));
      body.appendChild(e);
    } else {
      var t = el('table', 'tbl live-tbl');
      t.innerHTML = '<thead><tr><th>السهم</th><th>مستوى الاختراق</th><th>السعر الحالي</th>' +
        '<th>الفرق عن المستوى</th><th>الحالة</th><th>إغلاق التحليل</th></tr></thead>';
      var tb = el('tbody');
      var byT = {};
      sigs.forEach(function (s) { byT[s.ticker] = s; });
      items.forEach(function (it) {
        var s = byT[it.ticker] || {};
        var tr = el('tr');
        tr.appendChild(el('td', 'num', it.ticker));
        tr.appendChild(el('td', 'num', it.level == null ? '—' : px(it.level)));
        tr.appendChild(el('td', 'num', px(it.px)));
        tr.appendChild(el('td', it.vs_level_pct > 0 ? 'num up' : (it.vs_level_pct < 0 ? 'num down' : 'num'),
          it.vs_level_pct == null ? '—' : pct(it.vs_level_pct)));
        var td = el('td');
        td.appendChild(el('span', 'pill ' + (it.above_level ? 'ver' : 'prov'),
          it.above_level == null ? 'مستوى غير متاح' : (it.above_level ? 'فوق المستوى' : 'تحت المستوى')));
        tr.appendChild(td);
        tr.appendChild(el('td', 'num', s.close == null ? '—' : px(s.close)));
        tb.appendChild(tr);
      });
      t.appendChild(tb);
      body.appendChild(t);
    }
    var bits = [];
    if (live.generated_at_cairo) bits.push('آخر تحديث للسعر: ' + live.generated_at_cairo + ' (القاهرة)');
    bits.push('بيتحدث كل ١٥ دقيقة أثناء التداول');
    if (live.session_open === false) bits.push('السوق مقفول — دي آخر أسعار معروفة');
    if (live.state !== 'ok') bits.push('مصدر الأسعار مش راد في آخر محاولة');
    if (live.source) bits.push('المصدر: ' + live.source);
    rich(meta, bits.join(' · '));
  }

  var LIVE_TIMER = null;
  function startLivePolling(sig) {
    function pull() {
      getJSON('data/live.json').then(function (l) {
        if (!l) return;
        window.__live = l;
        try { renderLiveCard(l, sig); } catch (e) {}
        try { renderTopBar(sig, l); } catch (e) {}
        try { renderProfiles(sig); } catch (e) {}
        try { renderReview(sig, V7); } catch (e) {}
        try { renderEval(sig, V7); } catch (e) {}
        try { renderWatch(sig); } catch (e) {}
        try { renderLog(sig); } catch (e) {}
        try { renderEval(sig, V7); } catch (e) {}
      });
    }
    pull();
    if (LIVE_TIMER) clearInterval(LIVE_TIMER);
    LIVE_TIMER = setInterval(pull, 120000);   // كل دقيقتين: بيقرا ملف الموقع، مش مصدر الأسعار
  }

  function normWatch(x) {
    var code = x.t || x.ticker || x.code || '';
    var px = x.px != null ? x.px : (x.close != null ? x.close : x.last);
    var to52 = x.to52 != null ? x.to52 : x.to52_pct;
    var volr = x.volr != null ? x.volr : x.volume_ratio;
    var level = x.level != null ? x.level : (x.breakout_level != null ? x.breakout_level : x.high252);
    if (level == null && px != null && to52 != null && (1 + to52 / 100) !== 0) {
      level = px / (1 + to52 / 100);
    }
    var need = x.need_pct != null ? x.need_pct : x.need;
    if (need == null && level != null && px) need = (level / px - 1) * 100;
    return { code: code, name: x.name || code, px: px, to52: to52, volr: volr, level: level, need: need };
  }

  function crossingFor(ticker) {
    var l = window.__live;
    if (!l || !l.crossings) return null;
    return l.crossings[ticker] || null;
  }

  function renderWatch(sig) {
    var box = $('watch'); box.innerHTML = '';
    var w = sig.watch;
    if (!w || typeof w !== 'object' || !w.items || !w.items.length) {
      var e = el('div', 'empty');
      e.appendChild(el('b', null, 'قسم المراقبة لسه مش منزّل.'));
      e.appendChild(document.createTextNode(' الليستة دي بتتولد من ملف التحليل (نفس مصدر الكارت) وبتظهر هنا أول ما ينزل — الموقع مش بيحسبها بنفسه.'));
      box.appendChild(e);
      return;
    }
    if (w.rule) { var r = el('div', 'rule'); rich(r, 'القاعدة: ' + w.rule); box.appendChild(r); }
    if (w.rule_note) { var rn = el('div', 'fine rulenote'); rich(rn, w.rule_note); box.appendChild(rn); }
    var t = el('table', 'tbl');
    t.innerHTML = '<thead><tr><th>الاسم</th><th>الكود</th><th>القطاع</th><th>الإغلاق</th><th>آخر سعر</th>' +
      '<th>المسافة من قمة ٥٢</th><th>الفوليوم / متوسطه</th><th>سعر التأكيد</th><th>بعيد عنه</th><th>سيولة ٢٠ ج</th><th>الحالة</th></tr></thead>';
    var tb = el('tbody');
    w.items.slice(0, 12).forEach(function (x) {
      var tr = el('tr');
      tr.appendChild(el('td', 'name', x.name || '—'));
      tr.appendChild(el('td', 'num', x.ticker));
      tr.appendChild(el('td', 'sector', x.sector || '—'));
      tr.appendChild(el('td', 'num', px(x.close)));
      tr.appendChild(liveCell(x.ticker));
      tr.appendChild(el('td', 'num', x.to52_pct == null ? '—' : n(x.to52_pct, 2) + '%'));
      tr.appendChild(el('td', 'num', x.vol_ratio == null ? '—' : n(x.vol_ratio, 2) + '×'));
      tr.appendChild(el('td', 'num', x.level == null ? '—' : px(x.level)));
      tr.appendChild(el('td', 'num', x.need_pct == null ? '—' : n(x.need_pct, 2) + '%'));
      tr.appendChild(el('td', 'num', x.turnover20_m == null ? '—' : n(x.turnover20_m, 1) + 'M'));
      var stt = el('td');
      var cx = crossingFor(x.ticker);
      var lit = liveItem(x.ticker);
      if (cx) {
        stt.appendChild(el('span', 'pill hit', 'لمس التأكيد'));
        var ctime = el('span', 'pxmeta');
        ctime.textContent = hhmm(cx.time) + (cx.px != null ? ' · ' + px(cx.px) : '');
        stt.appendChild(ctime);
        tr.className = 'hitrow';
      } else if (!lit || lit.px == null) {
        stt.appendChild(el('span', 'pill prov', 'مفيش سعر'));
      } else if (x.level != null && lit.px >= x.level) {
        stt.appendChild(el('span', 'pill wait', 'فوق التأكيد'));
      } else {
        stt.appendChild(el('span', 'pill tmo', 'لسه تحت التأكيد'));
      }
      tr.appendChild(stt);
      if (tr.children.length !== cols.length) {
        if (window.console) console.error('spike candidates: cells ' + tr.children.length + ' != headers ' + cols.length);
      }
      tb.appendChild(tr);
    });
    t.appendChild(tb);
    box.appendChild(t);

    if (w.excluded && w.excluded.length) {
      var ex = el('div', 'fine excluded');
      ex.appendChild(el('b', null, 'مستثنى: '));
      w.excluded.forEach(function (x, k) {
        if (k) ex.appendChild(document.createTextNode(' · '));
        var sp = el('span');
        sp.appendChild(ltr(x.ticker));
        sp.appendChild(document.createTextNode(' — ' + (x.reason || '')));
        ex.appendChild(sp);
      });
      box.appendChild(ex);
    }
  }

  function renderHistoryFallback(hist, sig) {
    var box = $('history'); box.innerHTML = '';
    var rows = (hist && hist.entries) || [];
    if (!rows.length) {
      box.appendChild(el('div', 'empty', 'السجل بيبدأ من أول جلسة بعد التشغيل.'));
      return;
    }
    var dates = rows.map(function (r) { return r.date; }).sort();
    $('hist-range').textContent = '— ' + arabicDate(dates[0]) + ' إلى ' + arabicDate(dates[dates.length - 1]);
    var t = el('table', 'tbl');
    t.innerHTML = '<thead><tr><th>التاريخ</th><th>السهم</th><th>دخول</th><th>وقف</th><th>هدف</th><th>النتيجة</th><th>عائد</th><th>جلسات</th></tr></thead>';
    var tb = el('tbody');
    rows.slice(0, 40).forEach(function (r) {
      var tr = el('tr');
      tr.appendChild(el('td', 'num', r.date));
      tr.appendChild(el('td', 'num', r.ticker));
      tr.appendChild(el('td', 'num', px(r.entry)));
      tr.appendChild(el('td', 'num', px(r.stop)));
      tr.appendChild(el('td', 'num', px(r.target)));
      var kind = r.outcome === 'هدف' ? 'tgt' : (r.outcome === 'وقف' ? 'stp' : (r.outcome === 'منتهي بالزمن' ? 'tmo' : 'wait'));
      var td = el('td'); td.appendChild(el('span', 'pill ' + kind, r.outcome)); tr.appendChild(td);
      tr.appendChild(el('td', r.ret_pct > 0 ? 'num up' : (r.ret_pct < 0 ? 'num down' : 'num'), r.ret_pct == null ? '—' : pct(r.ret_pct)));
      tr.appendChild(el('td', 'num', r.sessions || '—'));
      tb.appendChild(tr);
    });
    t.appendChild(tb);
    var hs = sig.history;
    if (hs) {
      var tot = el('tr', 'total');
      tot.appendChild(el('td', null, ''));
      tot.appendChild(el('td', null, 'الإجمالي'));
      tot.appendChild(el('td', 'num', ''));
      tot.appendChild(el('td', 'num', ''));
      tot.appendChild(el('td', 'num', ''));
      tot.appendChild(el('td', 'num', hs.closed + ' مقفول · ' + hs.open + ' مفتوح'));
      tot.appendChild(el('td', 'num', hs.avg_ret_pct == null ? '—' : pct(hs.avg_ret_pct)));
      tot.appendChild(el('td', 'num', hs.win_pct == null ? '—' : n(hs.win_pct, 1) + '%'));
      t.appendChild(tot);
    }
    box.appendChild(t);
  }


  /* ---------- السجل (log) + مراجعة الجلسة السابقة (review) ---------- */
  function statusKind(v) {
    return v === 'هدف' ? 'tgt' : (v === 'وقف' ? 'stp' : (v === 'مفتوح' ? 'wait' : 'tmo'));
  }

  function renderHistory(hist, sig) {
    if (sig && sig.log && sig.log.length) { renderLog(sig); return; }
    renderHistoryFallback(hist, sig);
  }

  function renderLog(sig) {
    var box = $('history'); box.innerHTML = '';
    var sess = sig.log.slice().sort(function (a, b) { return a.date < b.date ? 1 : -1; });
    var total = 0;
    sess.forEach(function (s) { total += (s.signals || []).length; });
    var oldest = sess[sess.length - 1].date, newest = sess[0].date;
    $('hist-range').textContent = '— ' + arabicDate(oldest) + ' إلى ' + arabicDate(newest) +
      ' · ' + i(sess.length) + ' جلسة · ' + i(total) + ' إشارة';
    var t = el('table', 'tbl log-tbl');
    t.innerHTML = '<thead><tr><th>التاريخ</th><th>السهم</th><th>دخول</th><th>وقف</th><th>هدف</th>' +
      '<th>آخر سعر</th><th>النتيجة</th><th>عائد</th><th>R</th><th>جلسات</th><th>سبب الخروج</th></tr></thead>';
    sess.forEach(function (s) {
      var tb = el('tbody', 'sess');
      var hr = el('tr', 'sesshead');
      var hd = el('td'); hd.colSpan = 11;
      hd.appendChild(el('b', null, arabicDate(s.date)));
      hd.appendChild(document.createTextNode(' · ' + ((s.signals || []).length ? i((s.signals || []).length) + ' إشارة' : 'مفيش إشارات')));
      hr.appendChild(hd); tb.appendChild(hr);
      if (!s.signals || !s.signals.length) {
        var er = el('tr', 'sessempty');
        var ed = el('td', 'fine'); ed.colSpan = 11;
        ed.textContent = 'مفيش إشارات في الجلسة دي — النموذج مطلعش سهم مطابق للشرط.';
        er.appendChild(ed); tb.appendChild(er);
      }
      (s.signals || []).forEach(function (x) {
        var tr = el('tr');
        tr.appendChild(el('td', 'num', ''));
        var tc = el('td', 'num');
        tc.appendChild(document.createTextNode(x.ticker));
        if (x.legacy) {
          var lp = el('span', 'pill legacy', 'أرقام كارت الصبح');
          if (x.legacy_note) lp.title = x.legacy_note;
          tc.appendChild(document.createTextNode(' '));
          tc.appendChild(lp);
        }
        if (x.data_stale) {
          var sp = el('span', 'pill stale', 'شمعة قديمة');
          sp.title = 'آخر شمعة للسهم ده قديمة — الرقم مش من إغلاق الجلسة';
          tc.appendChild(document.createTextNode(' '));
          tc.appendChild(sp);
        }
        tr.appendChild(tc);
        tr.appendChild(el('td', 'num', px(x.entry)));
        tr.appendChild(el('td', 'num', px(x.stop)));
        tr.appendChild(el('td', 'num', px(x.target)));
        tr.appendChild(liveCell(x.ticker));
        var sd = el('td'); sd.appendChild(el('span', 'pill ' + statusKind(x.status), x.status || '—')); tr.appendChild(sd);
        tr.appendChild(el('td', x.pnl_pct > 0 ? 'num up' : (x.pnl_pct < 0 ? 'num down' : 'num'),
          x.pnl_pct == null ? '—' : pct(x.pnl_pct)));
        tr.appendChild(el('td', x.outcome_r > 0 ? 'num up' : (x.outcome_r < 0 ? 'num down' : 'num'),
          x.outcome_r == null ? '—' : n(x.outcome_r, 2) + 'R'));
        tr.appendChild(el('td', 'num', x.days_held == null ? '—' : i(x.days_held)));
        var rc = el('td', 'reason');
        rich(rc, x.exit_reason_ar || '—');
        tr.appendChild(rc);
        tb.appendChild(tr);
        if (x.legacy && x.legacy_numbers) {
          var lr = el('tr', 'legacyrow');
          var ld = el('td', 'fine'); ld.colSpan = 11;
          var ln = x.legacy_numbers;
          rich(ld, (x.legacy_note ? x.legacy_note + ' — ' : '') +
            'الأرقام القديمة: دخول ' + n(ln.entry, 3) + ' · وقف ' + n(ln.stop, 3) + ' · هدف ' + n(ln.target, 3) +
            (ln.risk != null ? ' · مخاطرة ' + n(ln.risk, 1) + '٪' : ''));
          lr.appendChild(ld); tb.appendChild(lr);
        }
      });
      t.appendChild(tb);
    });
    box.appendChild(t);
    var fn = el('p', 'fine');
    rich(fn, 'كل صف جاي من ملف التحليل زي ما هو (log في card_rows.json) — التاريخ والسعر والنتيجة وسبب الخروج. الصفوف اللي عليها «أرقام كارت الصبح» اتعرضت في كارت الصبح بأرقام النسخة القديمة (دخول بكسر مستوى التأكيد)، والأرقام القديمة مكتوبة تحتها بالظبط.');
    box.appendChild(fn);
  }

  function renderReview(sig, v7) {
    var box = $('review'); if (!box) return;
    box.innerHTML = '';
    if (!v7 || !(v7.picks || []).length) {
      var e0 = el('div', 'empty');
      e0.appendChild(el('b', null, 'أسهم الجلسة لسه مش منزّلة.'));
      e0.appendChild(document.createTextNode(' القسم ده بيعرض أسماء كارت الصبح ونتيجة كل اسم — الموقع مش بيحسب نتيجة بنفسه.'));
      box.appendChild(e0);
    } else {
      var dt = $('rev-date');
      if (dt) dt.textContent = '— ' + (v7.card_label || 'كارت الصبح') + ' · ' + arabicDate(v7.card_date);
      if (v7.summary_ar) {
        var smn = el('div', 'notice caveat');
        rich(smn, v7.summary_ar);
        box.appendChild(smn);
      }
      var t = el('table', 'tbl');
      t.innerHTML = '<thead><tr><th>السهم</th><th>الدخول</th><th>الوقف</th><th>الهدف</th>' +
        '<th>إغلاق النهاردة</th><th>آخر سعر</th><th>النهاردة</th></tr></thead>';
      var tb = el('tbody');
      (v7.picks || []).forEach(function (x) {
        var tr = el('tr');
        tr.appendChild(el('td', 'num', x.ticker));
        tr.appendChild(el('td', 'num', px(x.entry)));
        tr.appendChild(el('td', 'num', px(x.stop)));
        tr.appendChild(el('td', 'num', px(x.target)));
        tr.appendChild(el('td', 'num', px(x.close)));
        tr.appendChild(liveCell(x.ticker));
        var stc = el('td');
        var kind = x.triggered === true ? 'wait' : (x.triggered === false ? 'tmo' : 'prov');
        stc.appendChild(el('span', 'pill ' + kind, x.status_ar || '—'));
        tr.appendChild(stc);
        tb.appendChild(tr);
        if (x.comment_ar) {
          var cr = el('tr', 'whyrow');
          var cd = el('td'); cd.colSpan = 7;
          var cw = el('div', 'why'); rich(cw, x.comment_ar);
          cd.appendChild(cw); cr.appendChild(cd); tb.appendChild(cr);
        }
      });
      t.appendChild(tb); box.appendChild(t);

      var cf = v7.counterfactual;
      if (cf) {
        box.appendChild(el('h3', 'sub-h', 'لو الدخول كان بإغلاق الجلسة السابقة'));
        var ct = el('table', 'tbl cf-tbl');
        ct.innerHTML = '<thead><tr><th>السهم</th><th>دخول بالإغلاق</th><th>نتيجة النهاردة</th></tr></thead>';
        var cb = el('tbody');
        (cf.rows || []).forEach(function (r) {
          var tr = el('tr');
          tr.appendChild(el('td', 'num', r.ticker));
          tr.appendChild(el('td', 'num', px(r.entry)));
          tr.appendChild(el('td', r.result_pct > 0 ? 'num up' : (r.result_pct < 0 ? 'num down' : 'num'),
            r.result_pct == null ? '—' : pct(r.result_pct)));
          cb.appendChild(tr);
        });
        ct.appendChild(cb); box.appendChild(ct);
        var cfp = el('p', 'fine');
        rich(cfp, (cf.rule_ar || '') + ' — ' + (cf.note_ar || ''));
        box.appendChild(cfp);
      }
      if (v7.absent_ar) {
        box.appendChild(el('h3', 'sub-h', 'ليه الخمسة مش في كارت النهاردة'));
        var ab = el('p', 'fine');
        rich(ab, v7.absent_ar);
        box.appendChild(ab);
      }
      var src = el('p', 'fine');
      rich(src, v7.source_ar || '');
      box.appendChild(src);
    }
  }

  function renderEval(sig, v7) {
    var box = $('eval'); if (!box) return;
    box.innerHTML = '';
    var se = (sig && sig.session_eval) || null;
    var dt = $('eval-date');
    if (dt) dt.textContent = (se && se.date) ? '— جلسة ' + arabicDate(se.date) : ((sig && sig.review && sig.review.last_session) ? '— جلسة ' + arabicDate(sig.review.last_session) : '');
    if (!se) {
      var e0 = el('div', 'empty');
      e0.appendChild(el('b', null, 'تقييم الجلسة لسه مش منزّل.'));
      e0.appendChild(document.createTextNode(' بيظهر أول ما ملف التحليل يحمل بلوك session_eval.'));
      box.appendChild(e0);
      renderEngineReview(sig);
      return;
    }
    if (se.verdict_ar) { var vd = el('div', 'notice caveat'); rich(vd, se.verdict_ar); box.appendChild(vd); }
    var c = se.counts || {}, nw = se.net || {};
    var line = el('div', 'prof-stats');
    function stt(k, v) { var d = el('div', 'ps'); d.appendChild(el('b', null, i(v))); d.appendChild(el('span', null, k)); line.appendChild(d); }
    stt('اتنفذت', c.filled); stt('ضربت الهدف', c.target); stt('ضربت الوقف', c.stop);
    stt('مش اتنفذت', c.not_filled); stt('من غير بيانات', c.no_data);
    box.appendChild(line);
    var nl = el('div', 'rev-cmp');
    function side(lab, val, sub, cls) {
      var d = el('div', 'rev-side' + (cls ? ' ' + cls : ''));
      d.appendChild(el('span', 'rev-lab', lab));
      d.appendChild(el('b', 'rev-val', val));
      if (sub) d.appendChild(el('span', 'rev-sub', sub));
      nl.appendChild(d);
    }
    side('صافي R للجلسة', nw.r_net == null ? '—' : n(nw.r_net, 3) + 'R',
      'خام ' + (nw.r_gross == null ? '—' : n(nw.r_gross, 3) + 'R'), (nw.r_net != null && nw.r_net < 0) ? 'down' : 'up');
    side('صافي النسبة للصفقة', nw.pct_net == null ? '—' : pct(nw.pct_net),
      'خام ' + (nw.pct_gross == null ? '—' : pct(nw.pct_gross)), (nw.pct_net != null && nw.pct_net < 0) ? 'down' : 'up');
    box.appendChild(nl);
    if (nw.per_trade_note) { var pn = el('p', 'fine'); rich(pn, nw.per_trade_note); box.appendChild(pn); }
    if (se.basis) { var bs = el('p', 'fine'); rich(bs, se.basis); box.appendChild(bs); }

    var cx = se.context || {};
    if (cx.context_ar || cx.last_12 || cx.full) {
      box.appendChild(el('h3', 'sub-h', 'السياق — جلسة واحدة مش صورة'));
      var cl = el('div', 'rev-cmp');
      var l12 = cx.last_12 || {}, fu = cx.full || {};
      var d1 = el('div', 'rev-side down');
      d1.appendChild(el('span', 'rev-lab', 'آخر ' + i(l12.n) + ' صفقة مقفولة'));
      d1.appendChild(el('b', 'rev-val', l12.avg_r == null ? '—' : n(l12.avg_r, 3) + 'R'));
      d1.appendChild(el('span', 'rev-sub', 'فوز ' + i(l12.win) + ' / خسارة ' + i(l12.loss)));
      cl.appendChild(d1);
      var d2 = el('div', 'rev-side up');
      d2.appendChild(el('span', 'rev-lab', 'السجل الكامل'));
      d2.appendChild(el('b', 'rev-val', fu.expectancy_R == null ? '—' : n(fu.expectancy_R, 3) + 'R'));
      d2.appendChild(el('span', 'rev-sub', i(fu.signals) + ' إشارة · فوز ' + (fu.win_pct == null ? '—' : n(fu.win_pct, 1) + '٪')));
      cl.appendChild(d2);
      box.appendChild(cl);
      if (cx.context_ar) { var ca = el('p', 'fine'); rich(ca, cx.context_ar); box.appendChild(ca); }
    }

    var fb = se.feedback || [];
    box.appendChild(el('h3', 'sub-h', 'تعديلات القواعد' + (se.rules_changed != null ? ' — ' + i(se.rules_changed) : '')));
    if (!fb.length) {
      var e1 = el('div', 'empty');
      e1.appendChild(el('b', null, 'الجلسة دي مغيّرتش أي قاعدة.'));
      e1.appendChild(document.createTextNode(' صفر تعديل — مش كل جلسة لازم تطلع منها درس.'));
      box.appendChild(e1);
    } else {
      fb.forEach(function (f, k) {
        var cd = el('div', 'fbcard');
        var hd = el('div', 'fbhead');
        hd.appendChild(el('b', null, i(k + 1) + '. '));
        rich(hd, f.rule_ar || '');
        cd.appendChild(hd);
        if (f.forced_by_ar) { var p = el('p', 'fbline'); p.appendChild(el('span', 'fblab', 'اللي فرضها: ')); rich(p, f.forced_by_ar); cd.appendChild(p); }
        if (f.numbers_ar) { var p2 = el('p', 'fbline'); p2.appendChild(el('span', 'fblab', 'الأرقام: ')); rich(p2, f.numbers_ar); cd.appendChild(p2); }
        if (f.evidence_after_ar) { var p3 = el('p', 'fbline'); p3.appendChild(el('span', 'fblab', 'الدليل بعد التبني: ')); rich(p3, f.evidence_after_ar); cd.appendChild(p3); }
        box.appendChild(cd);
      });
    }
    if (se.feedback_note_ar) { var fn = el('p', 'fine'); rich(fn, se.feedback_note_ar); box.appendChild(fn); }
    if (se.not_attributed_ar) { var na = el('div', 'notice'); rich(na, se.not_attributed_ar); box.appendChild(na); }
    if (se.source) { var src = el('p', 'fine'); rich(src, se.source); box.appendChild(src); }
  }

  function renderEngineReview(sig) {
    var box = $('eval-engine'); if (!box) return;
    box.innerHTML = '';
    var rv = sig.review;
    if (!rv) {
      var e0 = el('div', 'empty');
      e0.appendChild(el('b', null, 'مراجعة المحرك لسه مش منزّلة.'));
      e0.appendChild(document.createTextNode(' بتظهر أول ما ملف التحليل يحمل بلوك review — الموقع مش بيحسب نتائج بنفسه.'));
      box.appendChild(e0);
      return;
    }
    box.appendChild(el('h3', 'sub-h', 'أرقام صفقات المحرك (base_2r)'));
    var sm = rv.summary || {}, st = sig.stats || {};

    var cmp = el('div', 'rev-cmp');
    function side(lab, val, sub, cls) {
      var c = el('div', 'rev-side' + (cls ? ' ' + cls : ''));
      c.appendChild(el('span', 'rev-lab', lab));
      c.appendChild(el('b', 'rev-val', val));
      if (sub) c.appendChild(el('span', 'rev-sub', sub));
      cmp.appendChild(c);
    }
    side('آخر ' + i(sm.closed_shown) + ' صفقة مقفولة',
      sm.avg_r_closed == null ? '—' : n(sm.avg_r_closed, 3) + 'R',
      'أهداف ' + i(sm.targets) + ' · وقفات ' + i(sm.stops) + ' · وقت ' + i(sm.timeouts),
      (sm.avg_r_closed != null && sm.avg_r_closed < 0) ? 'down' : 'up');
    side('كل الصفقات من ٢٠١٨',
      st.expectancy_R == null ? '—' : n(st.expectancy_R, 3) + 'R',
      (st.win_pct == null ? '—' : n(st.win_pct, 1) + '٪ وصول') + ' · ' + i(st.signals) + ' صفقة مقاسة',
      'up');
    box.appendChild(cmp);
    var bn = el('p', 'fine');
    rich(bn, 'الرقمين من نفس الملف ومن نفس الصفقات — واحد لآخر فترة وواحد لكل التاريخ. ' + (rv.basis || ''));
    box.appendChild(bn);

    var pos = rv.positions || [], closed = rv.closed || [], broken = rv.broken || [];
    if (pos.length) {
      box.appendChild(el('h3', 'sub-h', 'مراكز مفتوحة'));
      var t1 = el('table', 'tbl');
      t1.innerHTML = '<thead><tr><th>السهم</th><th>تاريخ الإشارة</th><th>دخول</th><th>وقف</th><th>هدف</th>' +
        '<th>آخر سعر</th><th>آخر إغلاق</th><th>عائد</th><th>بعيد عن الوقف</th><th>بعيد عن الهدف</th><th>الحالة</th></tr></thead>';
      var b1 = el('tbody');
      pos.forEach(function (x) {
        var tr = el('tr');
        tr.appendChild(el('td', 'num', x.ticker));
        tr.appendChild(el('td', 'num', x.signal_date || '—'));
        tr.appendChild(el('td', 'num', px(x.entry)));
        tr.appendChild(el('td', 'num', px(x.stop)));
        tr.appendChild(el('td', 'num', px(x.target)));
        tr.appendChild(liveCell(x.ticker));
        tr.appendChild(el('td', 'num', px(x.close_now)));
        tr.appendChild(el('td', x.pnl_pct > 0 ? 'num up' : (x.pnl_pct < 0 ? 'num down' : 'num'), pct(x.pnl_pct)));
        tr.appendChild(el('td', 'num', x.distance_to_stop_pct == null ? '—' : n(x.distance_to_stop_pct, 2) + '٪'));
        tr.appendChild(el('td', 'num', x.distance_to_target_pct == null ? '—' : n(x.distance_to_target_pct, 2) + '٪'));
        var td = el('td'); td.appendChild(el('span', 'pill ' + statusKind(x.status), x.status || '—')); tr.appendChild(td);
        b1.appendChild(tr);
        var rr = el('tr', 'whyrow');
        var rd = el('td', 'reason'); rd.colSpan = 11;
        rich(rd, x.exit_reason_ar || '');
        rr.appendChild(rd); b1.appendChild(rr);
      });
      t1.appendChild(b1); box.appendChild(t1);
    } else {
      var e1 = el('div', 'empty');
      e1.appendChild(el('b', null, 'مفيش مراكز مفتوحة من الجلسة السابقة.'));
      box.appendChild(e1);
    }

    if (closed.length) {
      box.appendChild(el('h3', 'sub-h', 'آخر صفقات مقفولة'));
      var t2 = el('table', 'tbl');
      t2.innerHTML = '<thead><tr><th>السهم</th><th>إشارة</th><th>إغلاق</th><th>دخول</th><th>خروج</th>' +
        '<th>آخر سعر</th><th>النتيجة</th><th>عائد</th><th>R</th><th>جلسات</th><th>سبب الخروج</th></tr></thead>';
      var b2 = el('tbody');
      closed.forEach(function (x) {
        var tr = el('tr');
        tr.appendChild(el('td', 'num', x.ticker));
        tr.appendChild(el('td', 'num', x.signal_date || '—'));
        tr.appendChild(el('td', 'num', x.close_date || '—'));
        tr.appendChild(el('td', 'num', px(x.entry)));
        tr.appendChild(el('td', 'num', px(x.close_now)));
        tr.appendChild(liveCell(x.ticker));
        var td = el('td'); td.appendChild(el('span', 'pill ' + statusKind(x.status), x.status || '—')); tr.appendChild(td);
        tr.appendChild(el('td', x.pnl_pct > 0 ? 'num up' : (x.pnl_pct < 0 ? 'num down' : 'num'), pct(x.pnl_pct)));
        tr.appendChild(el('td', x.outcome_r > 0 ? 'num up' : (x.outcome_r < 0 ? 'num down' : 'num'),
          x.outcome_r == null ? '—' : n(x.outcome_r, 2) + 'R'));
        tr.appendChild(el('td', 'num', x.days_held == null ? '—' : i(x.days_held)));
        var rc = el('td', 'reason'); rich(rc, x.exit_reason_ar || '—'); tr.appendChild(rc);
        b2.appendChild(tr);
      });
      t2.appendChild(b2); box.appendChild(t2);
    }

    if (!broken.length) {
      var e2 = el('div', 'empty');
      e2.appendChild(el('b', null, 'مفيش سهم كسر شرطه النهاردة.'));
      if (sm.note) e2.appendChild(document.createTextNode(' ' + sm.note));
      box.appendChild(e2);
    } else {
      box.appendChild(el('h3', 'sub-h', 'كسر الشرط'));
      var t3 = el('table', 'tbl');
      t3.innerHTML = '<thead><tr><th>السهم</th><th>السبب</th></tr></thead>';
      var b3 = el('tbody');
      broken.forEach(function (x) {
        var tr = el('tr');
        tr.appendChild(el('td', 'num', x.ticker || '—'));
        var rc = el('td', 'reason'); rich(rc, x.reason_ar || x.exit_reason_ar || x.reason || '—'); tr.appendChild(rc);
        b3.appendChild(tr);
      });
      t3.appendChild(b3); box.appendChild(t3);
    }
  }

  /* ---------- سكشنات قابلة للطي ---------- */
  var COLLAPSE_KEY = 'egx_secs_v1';
  var COLLAPSE_IDS = ['prof-card', 'eval-card', 'review-card', 'watch-card', 'calc-card', 'stats-card', 'spike-card', 'spikec-card', 'hist-card'];
  function collapseState() {
    var s = null;
    try { s = JSON.parse(window.localStorage.getItem(COLLAPSE_KEY) || 'null'); } catch (e) {}
    return (s && typeof s === 'object') ? s : null;
  }
  function saveCollapse(id, open) {
    var s = collapseState() || {};
    s[id] = !!open;
    try { window.localStorage.setItem(COLLAPSE_KEY, JSON.stringify(s)); } catch (e) {}
  }
  function initCollapse() {
    var state = collapseState();
    COLLAPSE_IDS.forEach(function (id) {
      var sec = document.getElementById(id);
      if (!sec) return;
      var h = sec.querySelector('h2');
      if (!h || h.querySelector('.sec-toggle')) return;
      var kids = [].slice.call(sec.children).filter(function (c) { return c !== h && c.className !== 'blk-head'; });
      if (!kids.length) return;
      var body = el('div', 'sec-body');
      kids.forEach(function (c) { body.appendChild(c); });
      sec.appendChild(body);
      var btn = el('button', 'sec-toggle');
      btn.type = 'button';
      btn.setAttribute('aria-label', 'فتح أو قفل القسم');
      btn.appendChild(el('span', 'arw', '▾'));
      h.appendChild(btn);
      var open = (state && typeof state[id] === 'boolean') ? state[id] : true;
      sec.setAttribute('data-open', open ? '1' : '0');
      body.hidden = !open;
      btn.addEventListener('click', function () {
        var nowOpen = sec.getAttribute('data-open') !== '1';
        if (nowOpen) {
          COLLAPSE_IDS.forEach(function (other) {
            if (other === id) return;
            var o = document.getElementById(other);
            if (!o || o.getAttribute('data-open') !== '1') return;
            o.setAttribute('data-open', '0');
            var ob = o.querySelector('.sec-body');
            if (ob) ob.hidden = true;
            saveCollapse(other, false);
          });
        }
        sec.setAttribute('data-open', nowOpen ? '1' : '0');
        body.hidden = !nowOpen;
        saveCollapse(id, nowOpen);
      });
    });
  }
  function openSection(id) {
    var sec = document.getElementById(id);
    if (!sec) return;
    if (sec.getAttribute('data-open') === '0') {
      var b = sec.querySelector('.sec-toggle');
      if (b) b.click();
    }
  }

  /* ---------- بحث الانفجارات المفاجئة (spike_research) ---------- */
  function spkTable(cols, rows, cells) {
    var t = el('table', 'tbl spk-tbl');
    var th = '<thead><tr>' + (cols || []).map(function (c) { return '<th>' + c + '</th>'; }).join('') + '</tr></thead>';
    t.innerHTML = th;
    var tb = el('tbody');
    (rows || []).forEach(function (r) {
      var tr = el('tr');
      cells(r).forEach(function (v) {
        if (v && v.nodeType) { var td = el('td'); td.appendChild(v); tr.appendChild(td); return; }
        var s = (v == null) ? '—' : String(v);
        var cls = 'num';
        if (/[<>]/.test(s) || s === '—') cls = 'fine';
        tr.appendChild(el('td', cls, s));
      });
      tb.appendChild(tr);
    });
    t.appendChild(tb);
    return t;
  }

  function spkP(text, cls) {
    var p = el('p', cls || 'spk-p');
    rich(p, text);
    return p;
  }

  function spkBlockInner(b) {
    var box = el('div', 'spk-body');
    if (b.lead_ar) box.appendChild(spkP(b.lead_ar, 'spk-lead'));

    if (b.id === 'question') {
      if (b.quote_ar) {
        var q = el('blockquote', 'spk-quote');
        rich(q, b.quote_ar);
        box.appendChild(q);
      }
      if (b.note_ar) box.appendChild(spkP(b.note_ar, 'fine'));

    } else if (b.id === 'definition') {
      (b.conditions || []).forEach(function (c) {
        var d = el('div', 'spk-cond');
        d.appendChild(el('b', null, i(c.n) + '. ' + (c.label_ar || '')));
        var rl = el('div', 'spk-rule'); rich(rl, c.rule_ar || ''); d.appendChild(rl);
        if (c.why_ar) { var w = el('div', 'fine'); rich(w, c.why_ar); d.appendChild(w); }
        box.appendChild(d);
      });
      if (b.excludes_ar) box.appendChild(spkP(b.excludes_ar, 'fine'));
      var st = b.stats || {};
      var stl = el('div', 'prof-stats');
      function stt(k, v) { var d = el('div', 'ps'); d.appendChild(el('b', null, v)); d.appendChild(el('span', null, k)); stl.appendChild(d); }
      if (st.median_move_pct != null) stt('وسيط الحركة', n(st.median_move_pct, 1) + '٪');
      if (st.median_volume_multiple != null) stt('وسيط الفوليوم', n(st.median_volume_multiple, 1) + '×');
      if (st.median_traded_value_egp != null) stt('وسيط قيمة التداول', i(Math.round(st.median_traded_value_egp / 1e6)) + 'M');
      if (st.limit_up_share_pct != null) stt('نسبة اللي قفل نسبته', n(st.limit_up_share_pct, 1) + '٪');
      if (st.symbols_with_event != null) stt('أسهم فيها انفجار', i(st.symbols_with_event));
      if (st.top10_symbols_share_pct != null) stt('حصة أكبر ١٠ أسهم', n(st.top10_symbols_share_pct, 1) + '٪');
      if (stl.childNodes.length) box.appendChild(stl);

    } else if (b.id === 'base_rate') {
      var big = el('div', 'spk-big');
      big.appendChild(el('b', null, b.value_pct == null ? '—' : n(b.value_pct, 2) + '٪'));
      big.appendChild(el('span', null, 'من أيام الأسهم'));
      box.appendChild(big);
      if (b.plain_ar) box.appendChild(spkP(b.plain_ar, 'spk-strong'));
      if (b.per_stock_per_year_ar) box.appendChild(spkP(b.per_stock_per_year_ar));
      var meta = [];
      if (b.n_stock_days != null) meta.push('أيام سهم متقاسّة ' + i(b.n_stock_days));
      if (b.n_events != null) meta.push('انفجارات ' + i(b.n_events));
      if (b.one_in_n != null) meta.push('١ من كل ' + i(b.one_in_n));
      if (meta.length) box.appendChild(spkP(meta.join(' · '), 'fine'));
      if (b.note_ar) box.appendChild(spkP(b.note_ar, 'fine'));

    } else if (b.id === 'sensitivity') {
      box.appendChild(spkTable(b.columns_ar, b.rows, function (r) {
        return [r.label_ar, i(r.events), r.base_rate_pct == null ? '—' : n(r.base_rate_pct, 2) + '٪'];
      }));
      if (b.note_ar) box.appendChild(spkP(b.note_ar, 'fine'));

    } else if (b.id === 'factors') {
      var order = ['consistent', 'weak', 'noise', 'below_average'];
      var labels = b.verdicts_ar || {};
      order.forEach(function (v) {
        var rows = (b.rows || []).filter(function (r) { return r.verdict === v; });
        if (!rows.length) return;
        var gh = el('h4', 'spk-group v-' + v);
        gh.appendChild(el('span', 'spk-vdot'));
        gh.appendChild(document.createTextNode((labels[v] || v) + ' — ' + i(rows.length) + ' شريحة'));
        box.appendChild(gh);
        box.appendChild(spkTable(b.columns_ar, rows, function (r) {
          return [r.factor_ar, r.bucket_ar,
            r.rate_pct == null ? '—' : n(r.rate_pct, 2) + '٪',
            r.lift == null ? '—' : n(r.lift, 2) + '×',
            i(r.n_stock_days), i(r.events),
            i(r.years_tested), i(r.years_lift_gt1) + ' / ' + i(r.years_tested)];
        }));
      });
      if (b.note_ar) box.appendChild(spkP(b.note_ar, 'fine'));

    } else if (b.id === 'contradictions') {
      (b.items || []).forEach(function (it) {
        var d = el('div', 'spk-cond');
        d.appendChild(el('b', null, it.label_ar || ''));
        if (it.numbers_ar) { var nl = el('div', 'spk-rule'); rich(nl, it.numbers_ar); d.appendChild(nl); }
        if (it.plain_ar) { var pl = el('div', 'fine'); rich(pl, it.plain_ar); d.appendChild(pl); }
        box.appendChild(d);
      });
      var rc = b.recurrence || {};
      if (rc.plain_ar || rc.prior_spike_share_pct != null) {
        var rl2 = el('p', 'spk-strong');
        var bits = [];
        if (rc.prior_spike_share_pct != null) bits.push(n(rc.prior_spike_share_pct, 1) + '٪');
        if (rc.median_gap_sessions != null) bits.push('وسيط الفاصل ' + i(rc.median_gap_sessions) + ' جلسة');
        rl2.appendChild(document.createTextNode(bits.join(' · ') + (bits.length ? ' — ' : '')));
        rich(rl2, rc.plain_ar || '');
        box.appendChild(rl2);
      }

    } else if (b.id === 'alert_test') {
      if (b.score_definition_ar && b.score_definition_ar.length) {
        box.appendChild(el('h4', 'spk-group', 'العوامل الستة اللي بتتجمّع في الدرجة'));
        var ul = el('ul', 'chips');
        b.score_definition_ar.forEach(function (x) { ul.appendChild(el('li', null, x)); });
        box.appendChild(ul);
      }
      if ((b.score_rows || []).length) {
        box.appendChild(el('h4', 'spk-group', 'احتمال الانفجار حسب الدرجة'));
        box.appendChild(spkTable(b.score_columns_ar, b.score_rows, function (r) {
          return [i(r.score), r.rate_pct == null ? '—' : n(r.rate_pct, 2) + '٪',
            r.lift == null ? '—' : n(r.lift, 2) + '×',
            r.share_of_days_pct == null ? '—' : n(r.share_of_days_pct, 1) + '٪'];
        }));
      }
      if ((b.alert_rows || []).length) {
        box.appendChild(el('h4', 'spk-group', 'لو استخدمناها كتنبيه'));
        box.appendChild(spkTable(b.alert_columns_ar, b.alert_rows, function (r) {
          return [r.rule_ar, i(r.per_year),
            r.hit_pct == null ? '—' : n(r.hit_pct, 2) + '٪',
            r.lift == null ? '—' : n(r.lift, 2) + '×',
            r.recall_pct == null ? '—' : n(r.recall_pct, 1) + '٪'];
        }));
        if (b.alert_note_ar) box.appendChild(spkP(b.alert_note_ar, 'fine'));
      }
      if ((b.next_day_rows || []).length) {
        box.appendChild(el('h4', 'spk-group', 'الجلسة اللي بعدها — تقلب ولا اتجاه؟'));
        box.appendChild(spkTable(b.next_day_columns_ar, b.next_day_rows, function (r) {
          return [i(r.score),
            r.mean_next_day_pct == null ? '—' : pct(r.mean_next_day_pct),
            r.median_next_day_pct == null ? '—' : pct(r.median_next_day_pct),
            r.p_down3_pct == null ? '—' : n(r.p_down3_pct, 1) + '٪',
            r.p_up_pct == null ? '—' : n(r.p_up_pct, 1) + '٪'];
        }));
      }
      var me = b.modern_era || {};
      if (me.years) {
        box.appendChild(spkP('في النظام الحالي (' + me.years + '): المعدل الطبيعي ' +
          (me.base_rate_pct == null ? '—' : n(me.base_rate_pct, 2) + '٪') +
          ' · الدرجة ٥ بتصيب ' + (me.score5_rate_pct == null ? '—' : n(me.score5_rate_pct, 1) + '٪') +
          ' (رفع ' + (me.score5_lift == null ? '—' : n(me.score5_lift, 1) + '×') + ')' +
          ' · تنبيهاتها ' + (me.score5_alerts_per_year == null ? '—' : i(me.score5_alerts_per_year)) + ' في السنة', 'spk-strong'));
      }
      if (b.verdict_ar) { var vd = el('div', 'spk-verdict'); rich(vd, b.verdict_ar); box.appendChild(vd); }
      if (b.recommendation_ar) { var rc2 = el('div', 'spk-rec'); rich(rc2, b.recommendation_ar); box.appendChild(rc2); }
      if (b.kind_note_ar) box.appendChild(spkP(b.kind_note_ar, 'fine'));

    } else if (b.id === 'regime') {
      var bl2 = el('div', 'spk-cmp');
      if (b.before_ar) { var bf = el('div', 'spk-side'); bf.appendChild(el('span', 'rev-lab', 'قبل')); rich(bf.appendChild(el('div', 'spk-rule')), b.before_ar); bl2.appendChild(bf); }
      if (b.after_ar) { var af = el('div', 'spk-side'); af.appendChild(el('span', 'rev-lab', 'بعد')); rich(af.appendChild(el('div', 'spk-rule')), b.after_ar); bl2.appendChild(af); }
      if (bl2.childNodes.length) box.appendChild(bl2);
      if ((b.events_by_year || []).length) {
        box.appendChild(spkTable(b.columns_ar, b.events_by_year, function (r) { return [i(r.year), i(r.events)]; }));
      }
      if (b.implication_ar) { var im = el('div', 'spk-verdict'); rich(im, b.implication_ar); box.appendChild(im); }
      if (b.source_ar || b.source_url) {
        var sp2 = el('p', 'fine');
        if (b.source_ar) sp2.appendChild(document.createTextNode(b.source_ar + ' '));
        if (b.source_url) {
          var a2 = el('a', 'spk-src', b.source_url);
          a2.href = b.source_url; a2.target = '_blank'; a2.rel = 'noopener noreferrer';
          sp2.appendChild(a2);
        }
        box.appendChild(sp2);
      }

    } else if (b.id === 'not_measured') {
      var ul2 = el('ul', 'spk-list');
      (b.items || []).forEach(function (it) {
        var li = el('li');
        li.appendChild(el('b', null, it.label_ar || ''));
        var tx = el('div', 'fine'); rich(tx, it.text_ar || ''); li.appendChild(tx);
        ul2.appendChild(li);
      });
      box.appendChild(ul2);

    } else {
      if (b.note_ar) box.appendChild(spkP(b.note_ar, 'fine'));
    }
    return box;
  }

  function renderSpike(sp) {
    var box = $('spike'); if (!box) return;
    box.innerHTML = '';
    if (!sp || !(sp.blocks || []).length) {
      var e = el('div', 'empty');
      e.appendChild(el('b', null, 'البحث لسه مش منزّل.'));
      e.appendChild(document.createTextNode(' بيظهر أول ما ملف spike_research.json ينزل.'));
      box.appendChild(e);
      return;
    }
    var sub = $('spike-sub');
    if (sub) rich(sub, sp.subtitle_ar || '');
    (sp.blocks || []).forEach(function (b, k) {
      var judg = b.kind === 'judgment';
      var wrap = el('section', 'spk-block ' + (judg ? 'judg' : 'meas'));
      var h = el('h3', 'spk-h');
      h.appendChild(el('span', 'spk-num', i(k + 1)));
      h.appendChild(document.createTextNode(b.label_ar || ''));
      h.appendChild(el('span', 'pill ' + (judg ? 'judgpill' : 'measpill'), judg ? 'رأي — مش قياس' : 'مقاس'));
      wrap.appendChild(h);
      wrap.appendChild(spkBlockInner(b));
      box.appendChild(wrap);
    });
    var src = sp.sources || [];
    if (src.length) {
      var sh = el('h3', 'spk-h');
      sh.appendChild(el('span', 'spk-num', ''));
      sh.appendChild(document.createTextNode('المصادر'));
      box.appendChild(sh);
      var ul = el('ul', 'spk-src-list');
      src.forEach(function (s) {
        var li = el('li');
        li.appendChild(document.createTextNode((s.label_ar || '') + ' — '));
        var a = el('a', 'spk-src', s.url || '');
        a.href = s.url || '#'; a.target = '_blank'; a.rel = 'noopener noreferrer';
        li.appendChild(a);
        ul.appendChild(li);
      });
      box.appendChild(ul);
    }
  }

  /* ---------- مرشحي الانفجار (spike_candidates) ---------- */
  function renderSpikeCand(sc) {
    var box = $('spikec'); if (!box) return;
    /* مجموعة «قبل الاختراق» بتيجي في ملف مستقل وقت النشر؛ لو الملف المدموج فيه prebreak بنستخدمه */
    if (sc && !sc.prebreak && window.__prebreak) sc.prebreak = window.__prebreak;
    box.innerHTML = '';
    if (!sc || !(sc.rows || []).length) {
      var e0 = el('div', 'empty');
      e0.appendChild(el('b', null, 'مفيش مرشحين انفجار في الملف.'));
      e0.appendChild(document.createTextNode(' القسم بيظهر أول ما spike_candidates.json ينزل.'));
      box.appendChild(e0);
      return;
    }
    var lab = $('spikec-label');
    if (lab) lab.textContent = sc.label_ar || '';

    // التحذير تحت العنوان مباشرة — مش في الهامش
    if (sc.caveat_ar) {
      var cav = el('div', 'notice caveat');
      rich(cav, sc.caveat_ar);
      box.appendChild(cav);
    }

    // عدّاد الدرجات فوق الليستة
    var c = sc.counts || {};
    var line = el('div', 'prof-stats spk-counts');
    function cnt(k, v, cls) {
      var d = el('div', 'ps' + (cls ? ' ' + cls : ''));
      d.appendChild(el('b', null, i(v)));
      d.appendChild(el('span', null, k));
      line.appendChild(d);
    }
    cnt('درجة ٦', c.score6, 'dim');
    cnt('درجة ٥', c.score5, 'dim');
    cnt('درجة ٤', c.score4);
    cnt('درجة ٣', c.score3);
    cnt('أقل من ٣', c.score_below3, 'dim');
    box.appendChild(line);

    var head = el('p', 'spk-strong');
    var bits = [];
    if (sc.universe_scored != null) bits.push('اتقيّم ' + i(sc.universe_scored) + ' سهم');
    if (sc.threshold_ar) bits.push(sc.threshold_ar);
    if (sc.as_of_bar) bits.push('شمعة ' + sc.as_of_bar);
    if (sc.for_session) bits.push('لجلسة ' + sc.for_session);
    rich(head, bits.join(' · '));
    box.appendChild(head);

    // جدول الليستة: أعمدة الملف + عمودين الاحتمال والرفع من score_columns_ar
    var cols = (sc.columns_ar || []).slice();
    var ref = {};
    (sc.score_reference || []).forEach(function (r) { ref[r.score] = r; });
    var sCols = sc.score_columns_ar || [];
    // الاحتمال (كل السنين) · الرفع (كل السنين) · الرفع (٢٠٢٢–٢٠٢٦) — كلها من رؤوس الملف
    if (sCols.length >= 5) { cols.push(sCols[1]); cols.push(sCols[2]); cols.push(sCols[4]); }

    var t = el('table', 'tbl spk-tbl cand-tbl');
    t.innerHTML = '<thead><tr>' + cols.map(function (x) { return '<th>' + x + '</th>'; }).join('') + '</tr></thead>';
    var tb = el('tbody');
    (sc.rows || []).forEach(function (r) {
      var tr = el('tr', r.ambiguous ? 'ambig' : '');
      tr.appendChild(el('td', 'num', i(r.rank)));
      var nd = el('td', 'name');
      nd.appendChild(el('b', 'tk', r.ticker || ''));
      nd.appendChild(document.createTextNode(' ' + (r.name || '')));
      if (r.ambiguous) {
        var ap = el('span', 'pill amb', 'اجتهاد');
        if (sc.ambiguous_note_ar) ap.title = sc.ambiguous_note_ar;
        nd.appendChild(document.createTextNode(' '));
        nd.appendChild(ap);
      }
      tr.appendChild(nd);
      tr.appendChild(el('td', 'num', i(r.score)));
      var fc = el('td', 'flags');
      var fl = el('div', 'flags-txt');
      fl.appendChild(el('b', null, i(r.flags_count) + ' × '));
      fl.appendChild(document.createTextNode((r.flags_ar || []).join(' · ')));
      fc.appendChild(fl);
      tr.appendChild(fc);
      tr.appendChild(el('td', r.move_pct > 0 ? 'num up' : (r.move_pct < 0 ? 'num down' : 'num'), pct(r.move_pct)));
      tr.appendChild(el('td', 'num', r.value_multiple == null ? '—' : n(r.value_multiple, 1) + '×'));
      tr.appendChild(el('td', 'num', r.vs_60d_high_pct == null ? '—' : n(r.vs_60d_high_pct, 1) + '٪'));
      tr.appendChild(el('td', 'num', r.vs_ma20_pct == null ? '—' : n(r.vs_ma20_pct, 1) + '٪'));
      tr.appendChild(el('td', 'num rate', r.rate_2022_2026_pct == null ? '—' : n(r.rate_2022_2026_pct, 2) + '٪'));
      tr.appendChild(el('td', 'num', r.rate_all_pct == null ? '—' : n(r.rate_all_pct, 2) + '٪'));
      var rf = ref[r.score] || {};
      tr.appendChild(el('td', 'num lift', rf.lift_all == null ? '—' : n(rf.lift_all, 2) + '×'));
      tr.appendChild(el('td', 'num lift', rf.lift_2022_2026 == null ? '—' : n(rf.lift_2022_2026, 2) + '×'));
      tb.appendChild(tr);
    });
    t.appendChild(tb);
    box.appendChild(t);

    /* نفس الصفوف كروت — بتظهر على العرض الصغير بدل الجدول (مفيش قصّ ولا سحب) */
    var cards = el('div', 'cand-cards');
    (sc.rows || []).forEach(function (r) {
      var cd = el('article', 'cand-card');
      var top = el('div', 'cc-top');
      var nm = el('div', 'cc-name');
      nm.appendChild(el('b', 'tk', r.ticker || ''));
      nm.appendChild(document.createTextNode(' ' + (r.name || '')));
      if (r.ambiguous) nm.appendChild(el('span', 'pill amb', 'اجتهاد'));
      top.appendChild(nm);
      top.appendChild(el('span', 'cc-rank', '#' + i(r.rank)));
      cd.appendChild(top);
      var kv = el('div', 'cc-kv');
      function pair(k, v, cls) {
        var w = el('div', 'cc-p');
        w.appendChild(el('span', 'cc-k', k));
        w.appendChild(el('span', 'cc-v' + (cls ? ' ' + cls : ''), v));
        kv.appendChild(w);
      }
      var rf2 = ref[r.score] || {};
      pair('الدرجة', i(r.score));
      pair('حركة اليوم', pct(r.move_pct), r.move_pct > 0 ? 'up' : (r.move_pct < 0 ? 'down' : ''));
      pair('قيمة التداول × الوسيط', r.value_multiple == null ? '—' : n(r.value_multiple, 1) + '×');
      pair('عن قمة ٦٠ جلسة', r.vs_60d_high_pct == null ? '—' : n(r.vs_60d_high_pct, 1) + '٪');
      pair('عن متوسط ٢٠ جلسة', r.vs_ma20_pct == null ? '—' : n(r.vs_ma20_pct, 1) + '٪');
      pair('الاحتمال (٢٠٢٢–٢٠٢٦)', r.rate_2022_2026_pct == null ? '—' : n(r.rate_2022_2026_pct, 2) + '٪');
      pair('الاحتمال (كل السنين)', r.rate_all_pct == null ? '—' : n(r.rate_all_pct, 2) + '٪');
      pair('الرفع (٢٠٢٢–٢٠٢٦)', rf2.lift_2022_2026 == null ? '—' : n(rf2.lift_2022_2026, 2) + '×');
      pair('الرفع (كل السنين)', rf2.lift_all == null ? '—' : n(rf2.lift_all, 2) + '×');
      cd.appendChild(kv);
      if (r.flags_ar && r.flags_ar.length) {
        var fl2 = el('p', 'cc-flags');
        fl2.appendChild(el('b', null, i(r.flags_count) + ' × '));
        fl2.appendChild(document.createTextNode(r.flags_ar.join(' · ')));
        cd.appendChild(fl2);
      }
      cards.appendChild(cd);
    });
    box.appendChild(cards);

    if (sc.ambiguous_note_ar) {
      var an = el('p', 'fine ambnote');
      rich(an, sc.ambiguous_note_ar);
      box.appendChild(an);
    }

    /* مجموعة «قبل الاختراق» — من sc.prebreak في نفس الملف.
       مفيش رقم بيتحسب هنا: كل خانة بتتطبع زي ما هي من الملف.
       الأعمدة بتيجي من columns_ar، والحقول بترتيبها الثابت في الملف. */
    var pb = sc.prebreak;
    if (pb && (pb.rows || []).length) {
      box.appendChild(el('h4', 'spk-group', pb.label_ar || 'قبل الاختراق'));
      if (pb.caveat_ar) {
        var pcv = el('div', 'notice caveat');
        rich(pcv, pb.caveat_ar);
        box.appendChild(pcv);
      }
      var pm = [];
      if (pb.count != null) pm.push(i(pb.count) + ' سهم');
      if (pb.universe_scored != null) pm.push('من ' + i(pb.universe_scored) + ' سهم اتفحصوا');
      if (pb.as_of_bar) pm.push('شمعة ' + pb.as_of_bar);
      if (pb.for_session) pm.push('لجلسة ' + pb.for_session);
      if (pm.length) {
        var pmLine = el('p', 'spk-strong');
        rich(pmLine, pm.join(' · '));
        box.appendChild(pmLine);
      }
      if (pb.rule_ar) {
        var prLine = el('p', 'fine');
        rich(prLine, pb.rule_ar);
        box.appendChild(prLine);
      }
      var FIELDS = ['rank', 'ticker', 'close', 'vol_x', 'cpos', 'move_pct', 'vs_52w_close_pct', 'need_to_high_pct'];
      var pcols = (pb.columns_ar || []).slice();
      if (!pcols.length) pcols = FIELDS.slice();
      var pt = el('table', 'tbl spk-tbl cand-tbl');
      pt.innerHTML = '<thead><tr>' + pcols.map(function (x) { return '<th>' + x + '</th>'; }).join('') + '</tr></thead>';
      var ptb = el('tbody');
      (pb.rows || []).forEach(function (r) {
        var tr = el('tr');
        FIELDS.slice(0, pcols.length).forEach(function (f) {
          var v = r[f];
          var td;
          if (f === 'ticker') {
            td = el('td', 'name');
            td.appendChild(el('b', 'tk', v || ''));
          } else if (f === 'rank') {
            td = el('td', 'num', i(v));
          } else if (f === 'close') {
            td = el('td', 'num', v == null ? '—' : n(v, 2));
          } else if (f === 'vol_x') {
            td = el('td', 'num', v == null ? '—' : n(v, 2) + '×');
          } else if (f === 'cpos') {
            td = el('td', 'num', v == null ? '—' : n(v, 2));
          } else if (f === 'move_pct') {
            td = el('td', v > 0 ? 'num up' : (v < 0 ? 'num down' : 'num'), v == null ? '—' : pct(v));
          } else {
            td = el('td', 'num', v == null ? '—' : n(v, 1) + '٪');
          }
          tr.appendChild(td);
        });
        ptb.appendChild(tr);
      });
      pt.appendChild(ptb);
      box.appendChild(pt);
      if ((pb.excluded_events || []).length) {
        var pex = el('p', 'fine');
        var exBits = pb.excluded_events.map(function (e) {
          return (e.ticker || '') + ' ' + (e.date || '') + (e.detail_ar ? ' — ' + e.detail_ar : '');
        });
        rich(pex, 'اتشال من المجموعة (حدث حقوق): ' + exBits.join(' · '));
        box.appendChild(pex);
      }
      if (pb.measured && pb.measured.r3_pct != null) {
        var pmz = el('p', 'fine');
        rich(pmz, 'المقاس على الشرط ده: بعد ٣ جلسات ' + pct(pb.measured.r3_pct) + ' بعد التكلفة · خط الأساس ' + pct(pb.measured.baseline_r3_pct));
        box.appendChild(pmz);
      }
    }

    if ((sc.score_reference || []).length) {
      var sh = el('h4', 'spk-group', 'الاحتمال حسب الدرجة');
      box.appendChild(sh);
      var st = el('table', 'tbl spk-tbl');
      st.innerHTML = '<thead><tr>' + sCols.map(function (x) { return '<th>' + x + '</th>'; }).join('') + '</tr></thead>';
      var sb = el('tbody');
      sc.score_reference.forEach(function (r) {
        var tr = el('tr');
        tr.appendChild(el('td', 'num', i(r.score)));
        tr.appendChild(el('td', 'num', r.rate_all_pct == null ? '—' : n(r.rate_all_pct, 2) + '٪'));
        tr.appendChild(el('td', 'num', r.lift_all == null ? '—' : n(r.lift_all, 2) + '×'));
        tr.appendChild(el('td', 'num', r.rate_2022_2026_pct == null ? '—' : n(r.rate_2022_2026_pct, 2) + '٪'));
        tr.appendChild(el('td', 'num', r.lift_2022_2026 == null ? '—' : n(r.lift_2022_2026, 2) + '×'));
        sb.appendChild(tr);
      });
      st.appendChild(sb);
      box.appendChild(st);
    }
    var br = el('p', 'fine');
    var bb = [];
    if (sc.base_rate_all_pct != null) bb.push('المعدل الطبيعي لكل السنين ' + n(sc.base_rate_all_pct, 2) + '٪');
    if (sc.base_rate_2022_2026_pct != null) bb.push('وفي ٢٠٢٢–٢٠٢٦ ' + n(sc.base_rate_2022_2026_pct, 2) + '٪');
    if (bb.length) { rich(br, bb.join(' · ') + ' — الرقم جنب كل سهم هو احتمال انفجار الجلسة اللي بعده، مش احتمال مكسب.'); box.appendChild(br); }
  }

  function renderStats(sig) {
    var cfg = (sig.engine && sig.engine.config) || {};
    var m = cfg.measured || {};
    var st = sig.stats || {}, fn = sig.funnel || {}, pd = st.periods || {};
    rich($('stats-note'), [st.basis, cfg.source_note].filter(Boolean).join(' · '));
    var rows = [
      ['إشارات في السنة', i(st.per_year), ''],
      ['نسبة الوصول للهدف', st.win_pct == null ? '—' : n(st.win_pct, 1) + '%', ''],
      ['التوقع المقيس', st.expectancy_R == null ? '—' : n(st.expectancy_R, 3) + 'R', 'والتخطيط المستخدم ' + n(m.planning_r, 2) + 'R'],
      ['قيمة t', st.t == null ? '—' : n(st.t, 2), ''],
      ['إجمالي الإشارات المقاسة', st.signals == null ? '—' : i(st.signals) + ' في ' + i(st.years) + ' سنين', ''],
      ['أفضلية 2018 إلى 2021', pd['2018-21'] == null ? '—' : n(pd['2018-21'], 2) + 'R', 'لكل صفقة على 3 جلسات'],
      ['أفضلية 2022 إلى 2024', pd['2022-24'] == null ? '—' : n(pd['2022-24'], 2) + 'R', ''],
      ['أفضلية 2025 إلى 2026', pd['2025-26'] == null ? '—' : n(pd['2025-26'], 2) + 'R', ''],
      ['مسار الفلترة النهاردة', fn.universe == null ? '—' : i(fn.universe) + ' → ' + i(fn.passed_exec) + ' → ' + i(fn.qualified), 'كون ← عدّوا فلتر التنفيذ ← مؤهلين']
    ];
    var t = $('stats'); t.innerHTML = '';
    var tb = el('tbody');
    rows.forEach(function (r) {
      var tr = el('tr');
      var td0 = el('td'); rich(td0, r[0]); tr.appendChild(td0);
      var td1 = el('td', 'num'); td1.appendChild(ltr(r[1])); tr.appendChild(td1);
      var td2 = el('td', 'fine');
      if (r[2]) rich(td2, r[2]);
      tr.appendChild(td2);
      tb.appendChild(tr);
    });
    t.appendChild(tb);

    var bars = $('stats-bars');
    if (bars) {
      bars.innerHTML = '';
      var maxP = Math.max(Math.abs(pd['2018-21'] || 0), Math.abs(pd['2022-24'] || 0), Math.abs(pd['2025-26'] || 0)) || 1;
      var defsBars = [
        ['أفضلية 2018–2021', pd['2018-21'], false],
        ['أفضلية 2022–2024', pd['2022-24'], false],
        ['أفضلية 2025–2026', pd['2025-26'], false],
        ['نسبة الوصول للهدف', st.win_pct, true]
      ];
      defsBars.forEach(function (b) {
        if (b[1] == null) return;
        var row = el('div', 'bar-row');
        row.appendChild(el('span', 'lbl', b[0]));
        var track = el('div', 'bar-track');
        var fill = el('div', 'bar-fill' + (b[2] ? ' amber' : ''));
        var pctW = b[2] ? Math.max(0, Math.min(100, b[1])) : Math.max(0, Math.min(100, (b[1] / maxP) * 100));
        fill.style.width = pctW.toFixed(1) + '%';
        track.appendChild(fill);
        row.appendChild(track);
        row.appendChild(el('span', 'val', b[2] ? n(b[1], 1) + '%' : n(b[1], 2) + 'R'));
        bars.appendChild(row);
      });
    }
    rich($('update-rule'), cfg.update_rule || '');
  }


  /* ---------- حاسبة الدخول: كل الحساب في المتصفح ---------- */
  var AMOUNT_KEY = 'egx_amount';
  var RISK_PCT = 1;                 // مخاطرة ١٪ من المبلغ المتاح

  function calcRows(sig, amount) {
    var risk = (amount > 0 ? amount : 0) * RISK_PCT / 100;
    var act = activeProfile(sig);
    var src = (act && act.signals) || (sig && sig.signals) || [];
    return src.map(function (s) {
      var per = Number(s.entry) - Number(s.stop);
      var row = { s: s, per: per, shares: 0, value: 0, loss: 0, profit: 0, rr: null };
      if (!(per > 0)) return row;
      row.shares = Math.floor(risk / per);
      row.value = row.shares * Number(s.entry);
      row.loss = row.shares * per;
      row.profit = row.shares * (Number(s.target) - Number(s.entry));
      row.rr = (Number(s.target) - Number(s.entry)) / per;
      return row;
    });
  }

  function renderCalc(sig) {
    var box = $('calc-body'); if (!box) return;
    box.innerHTML = '';
    var inp = $('amount');
    var amount = inp ? Number(inp.value) : 100000;
    if (!isFinite(amount) || amount < 0) amount = 0;
    var rows = calcRows(sig, amount);
    if (!rows.length) {
      box.appendChild(el('div', 'empty', 'مفيش إشارات في الجلسة دي — الحاسبة بتشتغل أول ما يكون فيه سهم مؤهل.'));
      return;
    }
    var t = el('table', 'tbl calc-tbl');
    t.innerHTML = '<thead><tr><th>السهم</th><th>عدد الأسهم</th><th>قيمة المركز</th>' +
      '<th>الخسارة لو ضرب الوقف</th><th>الربح لو وصل الهدف</th><th>الربح : المخاطرة</th></tr></thead>';
    var tb = el('tbody');
    rows.forEach(function (r) {
      var tr = el('tr');
      tr.appendChild(el('td', 'num', r.s.ticker));
      tr.appendChild(el('td', 'num', i(r.shares)));
      tr.appendChild(el('td', 'num', i(Math.round(r.value)) + ' ج'));
      tr.appendChild(el('td', 'num down', '−' + i(Math.round(r.loss)) + ' ج'));
      tr.appendChild(el('td', 'num up', '+' + i(Math.round(r.profit)) + ' ج'));
      tr.appendChild(el('td', 'num', r.rr == null ? '—' : '1 : ' + n(r.rr, 2)));
      tb.appendChild(tr);
      if (r.shares === 0) {
        var sr = el('tr', 'whyrow');
        var c = el('td'); c.colSpan = 6;
        var w = el('div', 'why');
        rich(w, 'المبلغ ده مش كفاية لسهم واحد بمخاطرة ١٪ على السهم ده — المخاطرة للسهم الواحد ' + n(r.per, 3) + ' جنيه.');
        c.appendChild(w); sr.appendChild(c); tb.appendChild(sr);
      }
    });
    t.appendChild(tb);
    box.appendChild(t);
    var rp = el('p', 'fine');
    rich(rp, 'مخاطرة الصفقة الواحدة: ' + i(Math.round(amount * RISK_PCT / 100)) + ' جنيه (' + RISK_PCT + '٪ من ' + i(amount) + ' ج).');
    box.appendChild(rp);
  }

  function bindCalc(sig) {
    var inp = $('amount');
    if (!inp) return;
    var saved = null;
    try { saved = window.localStorage.getItem(AMOUNT_KEY); } catch (e) {}
    if (saved && isFinite(Number(saved)) && Number(saved) > 0) inp.value = String(Number(saved));
    renderCalc(sig);
    inp.addEventListener('input', function () {
      try { window.localStorage.setItem(AMOUNT_KEY, String(inp.value || '')); } catch (e) {}
      renderCalc(sig);
    });
  }


  /* ---------- الهيدر الثابت + تعلّم السكشن النشط ---------- */
  /* ---------- باجر أفقي: السكشنات صفحة واحدة بتتبدّل يمين وشمال ---------- */
  /* ---------- هيكل الصفحة: بلوكات ---------- */
  var BLOCKS = [
    { id: 'snapshot', label: 'لقطة السوق', pages: ['hero', 'cls-card', 'live-card'] },
    { id: 'candidates', label: 'المرشحون', pages: ['prof-card', 'spikec-card', 'side-card'] },
    { id: 'followup', label: 'المتابعة والتقييم', pages: ['review-card', 'eval-card', 'movers-card', 'watch-card'] },
    { id: 'lessons', label: 'دروس تحليلية', pages: ['lessons-card'] },
    { id: 'tools', label: 'الأدوات والمنهج', pages: ['calc-card', 'stats-card', 'spike-card', 'hist-card', 'rule-card'] }
  ];

  function structureHeads() {
    var vis = [];
    BLOCKS.forEach(function (b) {
      b.pages.forEach(function (id) {
        var sec = $(id);
        if (!sec || sec.hidden) return;
        vis.push({ blk: b, sec: sec });
      });
    });
    var total = vis.length;
    vis.forEach(function (v, k) {
      var head = null, kids = v.sec.children;
      for (var i = 0; i < kids.length; i++) { if (kids[i].className === 'blk-head') { head = kids[i]; break; } }
      if (!head) { head = el('div', 'blk-head'); v.sec.insertBefore(head, v.sec.firstChild); }
      head.textContent = '';
      head.appendChild(el('span', 'bh-name', v.blk.label));
      head.appendChild(el('span', 'bh-pos', 'تبويب ' + (k + 1) + ' من ' + total));
    });
    BLOCKS.forEach(function (b) {
      b.pages.forEach(function (id) {
        var sec = $(id);
        if (sec && !sec.hidden) contentHost(sec);
      });
    });
    buildTopTabs();
    if (TAB_STATE.cur) showSection(TAB_STATE.cur, true);
  }

  /* ---------- دروس تحليلية ---------- */
  function lessonCard(L) {
    var card = el('article', 'lesson');

    var top = el('div', 'lesson-top');
    var side = el('div');
    var tk = el('div', 'lesson-tk');
    tk.appendChild(document.createTextNode((L.name || '') + ' '));
    if (L.tk) tk.appendChild(ltr(String(L.tk)));
    side.appendChild(tk);
    if (L.title) side.appendChild(el('div', 'lesson-date', L.title));
    top.appendChild(side);

    var right = el('div');
    right.style.textAlign = 'left';
    if (L.px != null && L.px !== '') {
      var line = el('div', 'lesson-tk');
      line.appendChild(ltr(String(L.px)));
      if (L.chg) {
        var ch = el('span');
        ch.textContent = ' ' + L.chg;
        ch.style.color = (L.cls === 'up' ? 'var(--green, #2ee88a)' : (L.cls === 'down' ? '#ff8a8a' : 'var(--muted2)'));
        line.appendChild(ch);
      }
      right.appendChild(line);
    }
    if (L.kicker) right.appendChild(el('div', 'lesson-date', L.kicker));
    top.appendChild(right);
    card.appendChild(top);

    if (L.img) {
      var box = el('div', 'lesson-chart');
      var img = el('img');
      img.src = assetUrl(L.img);
      img.alt = (L.title || L.name || 'شارت') + ' — ' + (L.tk || '');
      img.loading = 'lazy';
      box.appendChild(img);
      card.appendChild(box);
    }

    var body = el('div', 'lesson-body');

    if (L.case) {
      var c = L.case;
      var caseP = el('p', 'fine lesson-case');
      var bits = [];
      if (c.t || c.name) bits.push('الحالة: ' + [c.t, c.name].filter(Boolean).join(' — '));
      if (c.date) bits.push('من ' + arabicDate(c.date));
      if (c.entry != null) bits.push('دخول ' + n(c.entry, 2));
      if (c.exit != null) bits.push('خروج ' + n(c.exit, 2));
      if (c.ret != null) bits.push(pct(c.ret));
      if (c.days != null) bits.push(c.days + ' جلسة');
      if (c.pnl != null) bits.push('أثر ' + i(c.pnl) + ' جنيه');
      rich(caseP, bits.join(' · '));
      body.appendChild(caseP);
      if (c.note) { var cn = el('p', 'fine'); rich(cn, c.note); body.appendChild(cn); }
    }

    if (L.orders) {
      var ord = el('div', 'lesson-orders');
      [['الدخول', L.orders.entry], ['الوقف', L.orders.stop], ['الهدف', L.orders.target]].forEach(function (o) {
        if (o[1] == null) return;
        var d = el('div');
        var b = el('b');
        b.appendChild(ltr(n(o[1], 2)));
        d.appendChild(b);
        d.appendChild(el('span', o[0]));
        ord.appendChild(d);
      });
      if (ord.children.length) body.appendChild(ord);
      if (L.orders.note) {
        var warn = el('p', 'lesson-warn');
        rich(warn, L.orders.note);
        body.appendChild(warn);
      }
    }

    if (L.metric) {
      var m = L.metric;
      var mrow = el('div', 'lesson-metric');
      var a = el('div', 'lm-a');
      a.appendChild(el('span', null, m.a_lab || ''));
      var av = el('b');
      av.appendChild(ltr(String(m.a_val == null ? '—' : m.a_val)));
      a.appendChild(av);
      mrow.appendChild(a);
      var b2 = el('div', 'lm-b');
      b2.appendChild(el('span', null, m.b_lab || ''));
      var bv = el('b');
      bv.appendChild(ltr(String(m.b_val == null ? '—' : m.b_val)));
      b2.appendChild(bv);
      mrow.appendChild(b2);
      body.appendChild(mrow);
    }

    if (L.principle) { var p1 = el('p', 'lesson-principle'); rich(p1, L.principle); body.appendChild(p1); }
    if (L.conclusion) { var p2 = el('p', 'lesson-concl'); rich(p2, L.conclusion); body.appendChild(p2); }
    if (L.exercise) {
      var ex = el('p', 'lesson-ex');
      var exb = el('b', null, 'تمرين: ');
      ex.appendChild(exb);
      var exspan = el('span');
      rich(exspan, L.exercise);
      ex.appendChild(exspan);
      body.appendChild(ex);
    }
    if (L.verdict) { var vd = el('p', 'lesson-verdict'); rich(vd, L.verdict); body.appendChild(vd); }

    var meta = [];
    if (L.src) meta.push(L.src);
    if (L.orders && L.orders.risk_pct != null) meta.push('وقف ' + n(L.orders.risk_pct, 0) + '%');
    if (meta.length) { var mp = el('p', 'fine lesson-meta'); rich(mp, meta.join(' · ')); body.appendChild(mp); }

    card.appendChild(body);
    return card;
  }

  /* الدرس بيتقسم صفحتين: (شارت + أوامر) و(النص) — عشان يدخل في الشاشة من غير سكرول */
  function lessonParts(L) {
    var full = lessonCard(L);
    var top = el('article', 'lesson');
    var body = el('article', 'lesson lesson-text');
    var nums = el('article', 'lesson lesson-nums');
    var LONG = ['lesson-principle', 'lesson-concl', 'lesson-verdict', 'lesson-meta'];
    [].slice.call(full.children).forEach(function (c) {
      if ((c.className || '').indexOf('lesson-body') >= 0) {
        [].slice.call(c.children).forEach(function (inner) {
          var cls = (inner.className || '').toString();
          var isLong = LONG.some(function (k) { return cls.indexOf(k) >= 0; });
          (isLong ? body : nums).appendChild(inner);
        });
      } else {
        top.appendChild(c);
      }
    });
    var notes = el('article', 'lesson lesson-notes');
    var longs = el('article', 'lesson lesson-text');
    /* الأوامر والملاحظة والتمرين مع بعض في صفحة، والصورة لوحدها في صفحة */
    [].slice.call(top.children).forEach(function (c) {
      var cls = (c.className || '').toString();
      if (cls.indexOf('lesson-orders') >= 0) notes.appendChild(c);
    });
    [].slice.call(body.children).forEach(function (c) {
      var cls = (c.className || '').toString();
      if (cls.indexOf('lesson-ex') >= 0 || cls.indexOf('lesson-warn') >= 0) notes.appendChild(c);
      else longs.appendChild(c);
    });
    var out = [];
    if (top.children.length) out.push(top);
    if (nums.children.length) out.push(nums);
    if (notes.children.length) out.push(notes);
    if (longs.children.length) out.push(longs);
    return out;
  }

  function initLessons() {
    var sec = $('lessons-card'), host = $('lessons');
    if (!sec || !host) return Promise.resolve();
    return getJSON('data/lessons.json').then(function (d) {
      var list = Array.isArray(d) ? d.filter(function (x) { return x && (x.principle || x.img); }) : [];
      if (!list.length) { sec.hidden = true; return; }
      sec.hidden = false;
      host.textContent = '';
      var newest = list.slice().reverse();
      var grid = el('div', 'lessons-grid');
      newest.forEach(function (L) {
        lessonParts(L).forEach(function (part) { grid.appendChild(part); });
      });
      host.appendChild(grid);
      if ($('lessons-count')) $('lessons-count').textContent = '· ' + list.length + ' درس';
      if ($('lessons-note')) rich($('lessons-note'), 'كل درس: شارت الحالة، أرقام القياس، والنص التحليلي. الأوامر — لما تكون موجودة — محسوبة بقاعدة النموذج، مش أوامر اتنفذت.');
      structureHeads();
      initPagers();
    });
  }

  var TAB_LABELS = {
    'hero': 'الملخص', 'live-card': 'السعر الحالي', 'cls-card': 'تصنيف الجلسة',
    'prof-card': 'مرشحي الجلسة', 'spikec-card': 'مرشحي الانفجار', 'side-card': 'نموذج تاني',
    'review-card': 'أسهم جلسة اليوم', 'eval-card': 'تقييم الجلسة السابقة',
    'movers-card': 'اللي اتحرك النهاردة', 'watch-card': 'تحت المراقبة',
    'lessons-card': 'دروس تحليلية', 'calc-card': 'حاسبة الدخول', 'stats-card': 'الأرقام المقيسة',
    'spike-card': 'الانفجارات', 'hist-card': 'السجل', 'rule-card': 'الشرط المؤهل'
  };
  var TAB_STATE = { list: [], block: null, cur: null };

  function visibleSections() {
    var vis = [];
    BLOCKS.forEach(function (b) {
      b.pages.forEach(function (id) {
        var sec = $(id);
        if (!sec || sec.hidden) return;
        vis.push({ blk: b, sec: sec });
      });
    });
    return vis;
  }

  function sectionsOf(bid) {
    return TAB_STATE.list.filter(function (v) { return v.blk.id === bid; }).map(function (v) { return v.sec; });
  }

  function blockLabel(bid) {
    var out = bid;
    BLOCKS.forEach(function (b) { if (b.id === bid) out = b.label; });
    return out;
  }

  function compactChrome() {
    return window.innerHeight <= 540 || window.innerWidth <= 600;
  }

  function buildTopTabs() {
    var nav = $('topnav');
    if (!nav) return;
    TAB_STATE.list = visibleSections();
    nav.textContent = '';
    var sub = $('subnav');
    if (compactChrome()) {
      /* شاشة قصيرة: سطر تبويبات واحد لكل السكشنات، ومفيش صف تاني */
      if (sub) sub.hidden = true;
      TAB_STATE.list.forEach(function (v) {
        var a = el('a', null, TAB_LABELS[v.sec.id] || v.sec.id);
        a.href = '#' + v.sec.id;
        a.setAttribute('data-target', v.sec.id);
        if (v.sec.id === TAB_STATE.cur) a.classList.add('on');
        a.addEventListener('click', function (ev) { ev.preventDefault(); showSection(v.sec.id); });
        nav.appendChild(a);
      });
      return;
    }
    if (sub) sub.hidden = false;
    var seen = [];
    TAB_STATE.list.forEach(function (v) { if (seen.indexOf(v.blk.id) < 0) seen.push(v.blk.id); });
    seen.forEach(function (bid) {
      var secs = sectionsOf(bid);
      var a = el('a', null, blockLabel(bid));
      a.href = '#' + (secs.length ? secs[0].id : bid);
      a.setAttribute('data-block', bid);
      if (bid === TAB_STATE.block) a.classList.add('on');
      a.addEventListener('click', function (ev) { ev.preventDefault(); showBlock(bid); });
      nav.appendChild(a);
    });
  }

  function buildSubnav() {
    var sub = $('subnav');
    if (!sub) return;
    sub.textContent = '';
    var secs = sectionsOf(TAB_STATE.block);
    if (compactChrome() || secs.length < 2) { sub.hidden = true; return; }
    sub.hidden = false;
    secs.forEach(function (sec) {
      var a = el('a', 'sub-chip', TAB_LABELS[sec.id] || sec.id);
      a.href = '#' + sec.id;
      if (sec.id === TAB_STATE.cur) a.classList.add('on');
      a.addEventListener('click', function (ev) { ev.preventDefault(); showSection(sec.id); });
      sub.appendChild(a);
    });
  }

  function showSection(id, noHash) {
    var target = null, blk = null;
    TAB_STATE.list.forEach(function (v) { if (v.sec.id === id) { target = v.sec; blk = v.blk; } });
    if (!target) return;
    TAB_STATE.cur = id;
    TAB_STATE.block = blk.id;
    TAB_STATE.list.forEach(function (v) { v.sec.style.display = (v.sec === target) ? '' : 'none'; });
    var nav = $('topnav');
    if (nav) {
      [].slice.call(nav.querySelectorAll('a')).forEach(function (a) {
        var key = a.getAttribute('data-block');
        a.classList.toggle('on', key ? (key === blk.id) : (a.getAttribute('data-target') === id));
      });
    }
    buildSubnav();
    setTimeout(function () { repaginateSection(target); }, 60);
    if (!noHash) {
      try { history.replaceState(null, '', '#' + id); } catch (e) {}
      var sec = target;
      if (sec.scrollTop) sec.scrollTop = 0;
    }
  }

  function showBlock(bid, noHash) {
    var secs = sectionsOf(bid);
    if (!secs.length) return;
    showSection(secs[0].id, noHash);
  }

  var __rsz = null;
  function onResize() {
    clearTimeout(__rsz);
    __rsz = setTimeout(function () {
      buildTopTabs();
      var vis = [].slice.call(document.querySelectorAll('main.wrap > section')).filter(function (s) {
        return getComputedStyle(s).display !== 'none';
      });
      if (vis.length) repaginateSection(vis[0]);
    }, 180);
  }

  function initTabs() {
    buildTopTabs();
    var start = (location.hash || '').replace(/^#/, '');
    var ok = TAB_STATE.list.some(function (v) { return v.sec.id === start; });
    if (ok) showSection(start, true);
    else if (TAB_STATE.list.length) showBlock(TAB_STATE.list[0].blk.id, true);
    window.addEventListener('resize', onResize);
    window.addEventListener('orientationchange', onResize);
    window.addEventListener('hashchange', function () {
      var h = (location.hash || '').replace(/^#/, '');
      if (h) showSection(h, true);
    });
  }

  /* ---------- صفحات جوه التبويب: مفيش سكرول ---------- */
  var PAGERS = [
    { host: 'live-body', per: 1 },
    { host: 'profile-body', per: 1 },
    { host: 'spikec', per: 1 },
    { host: 'watch', per: 1 },
    { host: 'history', per: 1 },
    { host: 'spike', per: 1 },
    { host: 'review', per: 1 },
    { host: 'lessons', per: 1 },
    { host: 'eval', per: 1 },
    { host: 'hero', per: 1, mode: 'content' },
    { host: 'rule-card', per: 2, mode: 'content' }
  ];

  function pagerItems(host, mode) {
    if (mode === 'children') {
      return [].slice.call(host.children).filter(function (c) {
        return !(c.className + '').match(/pgbar|blk-head|sec-body|sec-content/);
      });
    }
    var rows = host.querySelectorAll('tbody tr');
    if (rows.length > 1) return [].slice.call(rows);
    var kids = [].slice.call(host.children).filter(function (c) {
      return !(c.className || '').toString().match(/pgbar/);
    });
    if (kids.length === 1 && kids[0].children.length > 1 && !kids[0].classList.contains('lesson')) {
      return [].slice.call(kids[0].children);
    }
    return kids;
  }

  function applyPager(host, per, mode) {
    if (!host) return;
    host.__applying = true;
    var items = pagerItems(host, mode);
    if (!items.length) return;
    var pages = Math.ceil(items.length / per);
    var old = host.querySelector(':scope > .pgbar');
    if (old) old.remove();
    var cur = Math.min(host.__page || 0, pages - 1);

    function show(p) {
      cur = p;
      host.__page = p;
      items.forEach(function (it, i) {
        it.style.display = (i >= p * per && i < (p + 1) * per) ? '' : 'none';
      });
      info.textContent = 'صفحة ' + (p + 1) + ' من ' + pages;
      prev.disabled = (p === 0);
      next.disabled = (p >= pages - 1);
    }

    var bar = el('div', 'pgbar');
    var prev = el('button', 'pg-btn', '›');
    var next = el('button', 'pg-btn', '‹');
    var info = el('span', 'pg-info');
    prev.type = 'button'; next.type = 'button';
    prev.setAttribute('aria-label', 'الصفحة اللي قبلها');
    next.setAttribute('aria-label', 'الصفحة اللي بعدها');
    prev.addEventListener('click', function () { if (cur > 0) show(cur - 1); });
    next.addEventListener('click', function () { if (cur < pages - 1) show(cur + 1); });
    bar.appendChild(prev); bar.appendChild(info); bar.appendChild(next);
    host.appendChild(bar);
    show(cur);
    host.setAttribute('data-paginated', '1');

    /* عدد الصفوف مش رقم ثابت: نقيس المساحة بعد ما التخطيط يستقر ونقلّل لحد ما يدخل */
    function adjust() {
      var sec = host;
      while (sec && sec.tagName !== 'SECTION') sec = sec.parentNode;
      if (!sec || !sec.clientHeight) return;
      var guard = 0;
      while (sec.scrollHeight - sec.clientHeight > 2 && per > 1 && guard < 40) {
        per -= 1;
        pages = Math.max(1, Math.ceil(items.length / per));
        if (cur >= pages) cur = pages - 1;
        show(cur);
        guard++;
      }
    }
    adjust();
    setTimeout(adjust, 50);
    setTimeout(function () { adjust(); host.__applying = false; }, 220);
  }

  function contentHost(sec) {
    var body = sec.querySelector(':scope > .sec-body');
    if (body) return body;
    var wrap = sec.querySelector(':scope > .sec-content');
    if (wrap) return wrap;
    wrap = el('div', 'sec-content');
    [].slice.call(sec.children).forEach(function (c) {
      if ((c.className + '').match(/blk-head/)) return;
      if (c.tagName === 'H2') return;
      wrap.appendChild(c);
    });
    sec.appendChild(wrap);
    return wrap;
  }

  /* شبكة أمان: أي سكشن لسه فايض عن الشاشة → صفحات بعنصر واحد */
  function fitSection(sec) {
    if (!sec || sec.hidden) return;
    if (sec.scrollHeight - sec.clientHeight <= 4) return;
    var host = contentHost(sec);
    if (host.getAttribute('data-fit') === '1') return;
    var kids = [].slice.call(host.children).filter(function (c) {
      return !(c.className + '').match(/pgbar|blk-head|sec-body/);
    });
    if (kids.length < 2) return;
    host.setAttribute('data-fit', '1');
    applyPager(host, 1, 'children');
  }

  function fitVisibleSection() {
    var vis = [].slice.call(document.querySelectorAll('main.wrap > section')).filter(function (s) {
      return getComputedStyle(s).display !== 'none';
    });
    if (vis.length) fitSection(vis[0]);
  }

  function pagerHost(p) {
    var sec = $(p.host);
    if (!sec) return null;
    if (p.mode === 'content') return sec.querySelector('.sec-content') || sec;
    return sec;
  }

  function repaginateSection(sec) {
    return;
    PAGERS.forEach(function (p) {
      var host = pagerHost(p);
      if (!host || !sec.contains(host)) return;
      host.__page = 0;
      applyPager(host, p.per, p.mode === 'content' ? 'children' : p.mode);
    });
  }

  function initPagers() {
    /* الصفحة بقت بتسكرول عادي — مفيش تقسيم لصفحات ولا شريط تنقل */
    return;
    PAGERS.forEach(function (p) {
      var host = pagerHost(p);
      if (!host) return;
      applyPager(host, p.per, p.mode);
      if (host.__watcher) host.__watcher.disconnect();
      var t = null;
      host.__watcher = new MutationObserver(function () {
        if (host.__applying) return;
        clearTimeout(t);
        t = setTimeout(function () { host.__page = 0; applyPager(host, p.per, p.mode); }, 60);
      });
      host.__watcher.observe(host, { childList: true, subtree: false });
    });
  }

  function initPager() {
    var main = document.querySelector('main.wrap');
    if (!main || document.getElementById('pager')) return;
    var secs = [].slice.call(main.children).filter(function (n) {
      return n.tagName === 'SECTION';
    });
    if (secs.length < 2) return;
    var pager = el('div', 'pager');
    pager.id = 'pager';
    main.insertBefore(pager, secs[0]);
    secs.forEach(function (sec, k) {
      if (sec.hidden && sec.id === 'cls-card') { /* ممكن يظهر بعدين */ }
      pager.appendChild(sec);
      sec.setAttribute('data-page', String(k));
      var nav = el('div', 'pg-nav');
      var prev = el('button', 'pg-btn', '‹');
      var next = el('button', 'pg-btn', '›');
      prev.type = 'button'; next.type = 'button';
      prev.setAttribute('aria-label', 'السكشن اللي قبله');
      next.setAttribute('aria-label', 'السكشن اللي بعده');
      prev.addEventListener('click', function () { goTo(k - 1); });
      next.addEventListener('click', function () { goTo(k + 1); });
      nav.appendChild(next); nav.appendChild(prev);
      if (k > 0) sec.appendChild(nav);
    });
    var total = secs.length;
    function goTo(i) {
      if (i < 0 || i >= total) return;
      var t = secs[i];
      if (t.hidden) return;
      t.scrollIntoView({ behavior: 'smooth', inline: 'start', block: 'nearest' });
    }
    pager.addEventListener('keydown', function (ev) {
      if (ev.key === 'ArrowLeft') { goTo(cur() + 1); }
      if (ev.key === 'ArrowRight') { goTo(cur() - 1); }
    });
    function cur() {
      var w = pager.clientWidth || 1;
      var best = 0, bestD = Infinity;
      secs.forEach(function (t, i) {
        var d = Math.abs(t.getBoundingClientRect().left - pager.getBoundingClientRect().left);
        if (d < bestD) { bestD = d; best = i; }
      });
      return best;
    }
    pager.tabIndex = 0;
    function fit() {
      var foot = document.querySelector('main.wrap > footer');
      var main = document.querySelector('main.wrap');
      var vh = window.innerHeight || document.documentElement.clientHeight;
      pager.style.height = '40px';
      var top = pager.getBoundingClientRect().top;
      var fh = 0;
      if (foot) {
        var fcs = getComputedStyle(foot);
        fh = foot.offsetHeight + (parseFloat(fcs.marginTop) || 0);
      }
      var pb = main ? (parseFloat(getComputedStyle(main).paddingBottom) || 0) : 0;
      var h = Math.max(280, vh - top - fh - pb - 2);
      for (var k = 0; k < 3; k++) {
        pager.style.height = h + 'px';
        var diff = document.documentElement.scrollHeight - vh;
        if (Math.abs(diff) <= 1) break;
        h = Math.max(240, h - diff);
      }
      pager.style.height = h + 'px';
    }
    fit();
    window.addEventListener('resize', fit);
    window.__pager = { goTo: goTo, cur: cur, secs: secs, fit: fit };
  }

  function initTopNav() {
    var nav = $('topnav');
    if (!nav) return;
    var links = [].slice.call(nav.querySelectorAll('a'));
    links.forEach(function (a) {
      a.addEventListener('click', function (ev) {
        var id = a.getAttribute('data-target');
        var sec = document.getElementById(id);
        if (!sec) return;
        ev.preventDefault();
        if (sec.hidden) sec.hidden = false;
        openSection(id);
        var pg = document.getElementById('pager');
        if (pg && sec.parentNode === pg) {
          sec.scrollIntoView({ behavior: 'smooth', inline: 'start', block: 'nearest' });
        } else {
          sec.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
        try { history.replaceState(null, '', '#' + id); } catch (e) {}
      });
    });
    function mark(id) {
      links.forEach(function (a) { a.classList.toggle('on', a.getAttribute('data-target') === id); });
    }
    if (!('IntersectionObserver' in window)) return;
    var seen = {};
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { seen[e.target.id] = e.isIntersecting ? e.intersectionRatio : 0; });
      var best = null, bestV = 0;
      Object.keys(seen).forEach(function (k) { if (seen[k] > bestV) { bestV = seen[k]; best = k; } });
      if (best) mark(best);
    }, { root: document.getElementById('pager') || null, rootMargin: '0px -45% 0px -45%', threshold: [0, .25, .5, 1] });
    links.forEach(function (a) {
      var sec = document.getElementById(a.getAttribute('data-target'));
      if (sec) io.observe(sec);
    });
  }

  function renderFoot(sig) {
    var cfg = (sig.engine && sig.engine.config) || {};
    rich($('disclaimer'), cfg.disclaimer || '');
    var cov = cfg.coverage || {};
    var bits = [];
    if (cov.verified != null) bits.push(cov.verified + ' من ' + cov.universe + ' سهم متحققين (' + cov.listed + ' مدرج) · ' + arabicDate(covDate(sig)));
    if (cfg.version) bits.push('الحزمة ' + cfg.version);
    if (sig.source) bits.push('مصدر الأسعار: ' + sig.source);
    if (sig.generated_at_cairo) bits.push('آخر تشغيل: ' + sig.generated_at_cairo);
    rich($('foot-meta'), bits.join(' · '));
  }


  /* ---------- اللي اتحرك النهاردة وليه (movers_why) ----------
     كل رقم بيتطبع زي ما هو من الملف — مفيش أي حساب هنا. */
  var MOVER_BUCKET_AR = { watch: 'مراقبة', no_pattern: 'بلا نمط', excluded: 'مستبعد', outside: 'بره الكون' };
  function dec(t) {
    return String(t == null ? '' : t).replace(/&amp;/g, '&').replace(/&lt;/g, '<')
      .replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#0?39;/g, "'");
  }
  function moverBucket(b) { return MOVER_BUCKET_AR[b] || b || '—'; }
  function moversTbl(cols, rows, fill) {
    var t = el('table', 'tbl');
    t.innerHTML = '<thead><tr>' + cols.map(function (c) { return '<th>' + c + '</th>'; }).join('') + '</tr></thead>';
    var tb = el('tbody');
    (rows || []).forEach(function (r) {
      var tr = el('tr');
      fill(tr, r);
      tb.appendChild(tr);
    });
    t.appendChild(tb);
    return t;
  }
  function renderMovers(mw) {
    var box = $('movers'); if (!box) return;
    box.innerHTML = '';
    if (!mw || !(mw.movers || []).length) {
      var e0 = el('div', 'empty');
      e0.appendChild(el('b', null, 'مفيش ملف حركة لسه.'));
      e0.appendChild(document.createTextNode(' السكشن بيظهر أول ما movers_why.json ينزل.'));
      box.appendChild(e0);
      return;
    }
    /* تاريخ الشمعة والجلسة أول سطر جوه المحتوى */
    var mb = [];
    if (mw.bar_date) mb.push('شمعة ' + mw.bar_date);
    if (mw.session) mb.push('لجلسة ' + mw.session);
    if (mw.generated_at_cairo) mb.push('اتولد ' + mw.generated_at_cairo);
    if (mb.length) {
      var meta = el('p', 'fine');
      rich(meta, mb.join(' · '));
      box.appendChild(meta);
    }

    /* التحذير فوق: ده تقييم بعدي مش توصية */
    var cav = el('div', 'notice caveat');
    rich(cav, (mw.caveat_ar ? mw.caveat_ar + ' ' : '') + 'ده تقييم بعدي للي حصل فعلاً في الجلسة، مش توصية ولا إشارة للجلسة الجاية.');
    box.appendChild(cav);

    var c = mw.counts || {};
    var line = el('div', 'prof-stats spk-counts');
    function cnt(k, v, cls) {
      var d = el('div', 'ps' + (cls ? ' ' + cls : ''));
      d.appendChild(el('b', null, i(v)));
      d.appendChild(el('span', null, k));
      line.appendChild(d);
    }
    cnt('اتحرك ±' + n(mw.threshold_pct, 1) + '٪', c.movers);
    cnt('طلع', c.up);
    cnt('نزل', c.down, 'dim');
    cnt('توقعناه', c.predicted);
    cnt('فاتنا', c.missed);
    cnt('توقعناه هادي', c.predicted_quiet, 'dim');
    if (c.hit_rate_pct != null) cnt('نسبة الإصابة ٪', c.hit_rate_pct, 'dim');
    box.appendChild(line);

    if (mw.market && mw.market.ar) {
      /* سطر السوق طويل ومخلوط عربي/لاتيني — بنقسّمه سطور قصيرة عشان البيدي ما يلخبطش */
      var mk = el('div', 'spk-strong');
      mk.appendChild(document.createTextNode(String(mw.market.ar)));
      if (mw.market.url) {
        var a = el('a', 'spk-src', 'المصدر');
        a.href = mw.market.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
        mk.appendChild(document.createTextNode(' · '));
        mk.appendChild(a);
      }
      box.appendChild(mk);
    }

    /* جدول اللي اتحرك: السهم + السبب في سطر تحته */
    box.appendChild(el('h4', 'spk-group', 'اللي اتحرك ±' + n(mw.threshold_pct, 1) + '٪ وسببه'));
    var t = el('table', 'tbl spk-tbl movers-tbl');
    t.innerHTML = '<thead><tr><th>#</th><th>السهم</th><th>الحركة</th><th>الحالة</th>'
      + '<th>فوليوم ×</th><th>عن قمة ٥٢ أسبوع</th><th>قيمة التداول (م)</th></tr></thead>';
    var tb = el('tbody');
    (mw.movers || []).forEach(function (r, k) {
      var tr = el('tr');
      tr.appendChild(el('td', 'num', i(k + 1)));
      var nd = el('td', 'name');
      nd.appendChild(el('b', 'tk', r.ticker || ''));
      var nm = el('span', 'nm', ' ' + dec(r.name));
      nd.appendChild(nm);
      tr.appendChild(nd);
      tr.appendChild(el('td', r.chg > 0 ? 'num up' : (r.chg < 0 ? 'num down' : 'num'), pct(r.chg)));
      tr.appendChild(el('td', 'num', moverBucket(r.bucket)));
      tr.appendChild(el('td', 'num', r.vol_x == null ? '—' : n(r.vol_x, 2) + '×'));
      tr.appendChild(el('td', 'num', r.vs_high == null ? '—' : n(r.vs_high, 1) + '٪'));
      tr.appendChild(el('td', 'num', r.turnover_m == null ? '—' : n(r.turnover_m, 1)));
      tb.appendChild(tr);

      var wr = el('tr', 'whyrow');
      var wd = el('td', 'whycell');
      wd.colSpan = 7;
      var why = el('div');
      var documented = r.reason_ar && r.reason_ar !== 'مفيش سبب موثق';
      if (documented) { why.appendChild(el('b', 'documented', 'السبب: ')); }
      why.appendChild(document.createTextNode(r.reason_ar || 'مفيش سبب موثق'));
      wd.appendChild(why);
      wr.appendChild(wd);
      tb.appendChild(wr);
    });
    t.appendChild(tb);
    box.appendChild(t);

    /* المقارنة: متوقعين · فاتنا · توقعناه ومطلعش */
    var cmp = mw.comparison || {};
    box.appendChild(el('h4', 'spk-group', 'اللي توقعناه مقابل اللي حصل'));
    var cbox = el('div', 'movers-cmp');

    cbox.appendChild(el('p', 'grp', 'توقعناه وطلع (' + i((cmp.predicted || []).length) + ')'));
    cbox.appendChild(moversTbl(['السهم', 'الحركة', 'الحالة'], cmp.predicted, function (tr, r) {
      tr.appendChild(el('td', 'name', r.ticker || ''));
      tr.appendChild(el('td', r.chg > 0 ? 'num up' : 'num down', pct(r.chg)));
      tr.appendChild(el('td', 'num', moverBucket(r.bucket)));
    }));

    cbox.appendChild(el('p', 'grp', 'فاتنا (' + i((cmp.missed || []).length) + ')'));
    cbox.appendChild(moversTbl(['السهم', 'الحركة', 'الحالة'], cmp.missed, function (tr, r) {
      tr.appendChild(el('td', 'name', r.ticker || ''));
      tr.appendChild(el('td', r.chg > 0 ? 'num up' : 'num down', pct(r.chg)));
      tr.appendChild(el('td', 'num', moverBucket(r.bucket)));
    }));

    cbox.appendChild(el('p', 'grp', 'توقعناه ومطلعش (' + i((cmp.predicted_quiet || []).length) + ')'));
    cbox.appendChild(moversTbl(['السهم', 'الحركة'], cmp.predicted_quiet, function (tr, r) {
      tr.appendChild(el('td', 'name', r.ticker || ''));
      tr.appendChild(el('td', r.chg > 0 ? 'num up' : (r.chg < 0 ? 'num down' : 'num'), pct(r.chg)));
    }));
    box.appendChild(cbox);

    if (cmp.feature_note_ar || mw.feature_note_ar) {
      box.appendChild(el('h4', 'spk-group', 'الفرق في صفات اللي فاتنا'));
      var fn = el('p', 'fine');
      rich(fn, cmp.feature_note_ar || mw.feature_note_ar);
      box.appendChild(fn);
    }
    if (cmp.fixable_ar) {
      box.appendChild(el('h4', 'spk-group', 'الحكم'));
      var fxA = el('p', 'fine');
      rich(fxA, cmp.fixable_ar);
      box.appendChild(fxA);
    }
    if ((mw.sources_checked || []).length) {
      box.appendChild(el('h4', 'spk-group', 'المصادر اللي اتفحصت'));
      var ul = el('ul', 'spk-src-list');
      (mw.sources_checked || []).forEach(function (s) {
        var li = el('li');
        var txt = String(s);
        var m = txt.match(/^(https?:\/\/\S+)\s*—?\s*([\s\S]*)$/);
        if (m) {
          var a = el('a', 'spk-src', m[1]);
          a.href = m[1]; a.target = '_blank'; a.rel = 'noopener noreferrer';
          li.appendChild(a);
          if (m[2]) li.appendChild(document.createTextNode(' — ' + m[2]));
        } else {
          li.appendChild(document.createTextNode(txt));
        }
        ul.appendChild(li);
      });
      box.appendChild(ul);
    }
    var foot = el('p', 'fine');
    var fb = [];
    if (mw.bar_date) fb.push('شمعة ' + mw.bar_date);
    if (mw.session) fb.push('لجلسة ' + mw.session);
    if (mw.generated_at_cairo) fb.push('اتولد ' + mw.generated_at_cairo);
    fb.push('تقييم بعدي مش توصية');
    rich(foot, fb.join(' · '));
    box.appendChild(foot);
  }


  /* ---------- نموذج تاني (side_model) — كل رقم بيتطبع زي ما هو من الملف ---------- */
  function sideBold(host, text) {
    host.textContent = '';
    String(text == null ? '' : text).split(/\*\*/).forEach(function (part, i) {
      if (!part) return;
      if (i % 2) host.appendChild(el('b', null, part));
      else host.appendChild(document.createTextNode(part));
    });
  }
  function sideStat(host, label, value, cls) {
    var d = el('div', 'ps' + (cls ? ' ' + cls : ''));
    d.appendChild(el('b', null, value));
    d.appendChild(el('span', null, label));
    host.appendChild(d);
  }
  function renderSide(sm) {
    var box = $('side'); if (!box) return;
    box.innerHTML = '';
    if (!sm || !sm.id) {
      var e0 = el('div', 'empty');
      e0.appendChild(el('b', null, 'مفيش ملف للنموذج التاني.'));
      box.appendChild(e0);
      return;
    }
    var lab = $('side-label');
    if (lab) lab.textContent = sm.title_ar || 'نموذج تاني';

    if (sm.subtitle_ar) {
      var sub = el('p', 'fine');
      sideBold(sub, sm.subtitle_ar);
      box.appendChild(sub);
    }

    /* التنبيهات — نص الملف زي ما هو */
    if ((sm.notices_ar || []).length) {
      var ntc = el('div', 'notice caveat side-notice');
      (sm.notices_ar || []).forEach(function (t) {
        var ln = el('div');
        sideBold(ln, t);
        ntc.appendChild(ln);
      });
      box.appendChild(ntc);
    }

    /* الحالة: شغال ولا مقفول النهاردة — من active في الملف */
    var on = sm.active === true;
    var st = el('div', on ? 'notice side-on' : 'notice caveat');
    var stT = el('div');
    stT.appendChild(el('b', null, on
      ? (sm.active_reason_ar || 'شغال النهاردة')
      : 'مقفول النهاردة — الأساسي عنده مرشحين النهاردة'));
    st.appendChild(stT);
    var pm = [];
    if (sm.primary_qualified) pm.push('الأساسي: ' + i(sm.primary_qualified.length) + ' مؤهل');
    if (sm.primary_watch) pm.push(i(sm.primary_watch.length) + ' مراقبة');
    if (sm.bar_date) pm.push('شمعة ' + sm.bar_date);
    if (pm.length) {
      var st2 = el('div');
      rich(st2, pm.join(' · '));
      st.appendChild(st2);
    }
    box.appendChild(st);

    /* أرقامه هو على الأيام الفاضية */
    var se = sm.stats_empty_days || {};
    box.appendChild(el('h4', 'spk-group', 'أرقامه على الأيام الفاضية'));
    var line = el('div', 'prof-stats spk-counts');
    if (se.signals != null) sideStat(line, 'إشارة', i(se.signals));
    if (se.win_pct != null) sideStat(line, 'فوز ٪', n(se.win_pct, 1));
    if (se.R != null) sideStat(line, 'R', (se.R > 0 ? '+' : '') + n(se.R, 3));
    if (se.t != null) sideStat(line, 't', n(se.t, 2));
    box.appendChild(line);

    var cov = [];
    if (se.coverage_pct != null) cov.push('تغطية ' + n(se.coverage_pct, 0) + '٪ من الأيام الفاضية');
    if (se.days_covered != null && se.empty_days != null) cov.push(i(se.days_covered) + ' يوم من ' + i(se.empty_days));
    if (se.per_year != null) cov.push(i(se.per_year) + ' إشارة/سنة');
    if (cov.length) { var cv = el('p', 'spk-strong'); rich(cv, cov.join(' · ')); box.appendChild(cv); }

    /* القاعدة */
    if ((sm.rule_ar || []).length) {
      box.appendChild(el('h4', 'spk-group', 'القاعدة'));
      var ol = el('ul', 'side-rule');
      (sm.rule_ar || []).forEach(function (t) {
        var li = el('li');
        sideBold(li, t);
        ol.appendChild(li);
      });
      box.appendChild(ol);
    }
    if (sm.exit_ar) {
      var ex = el('p', 'fine');
      rich(ex, sm.exit_ar);
      box.appendChild(ex);
    }

    /* المقارنة: كل الإشارات · الأيام الفاضية · خارج العينة */
    var sa = sm.stats_all || {}, oo = sm.oos || {};
    box.appendChild(el('h4', 'spk-group', 'الأرقام — كل الإشارات وخارج العينة'));
    var t = el('table', 'tbl side-tbl');
    t.innerHTML = '<thead><tr><th>المجموعة</th><th>إشارات</th><th>فوز ٪</th><th>R</th><th>t</th></tr></thead>';
    var tb = el('tbody');
    function row(label, o, winKey) {
      if (!o || !Object.keys(o).length) return;
      var tr = el('tr');
      tr.appendChild(el('td', 'name', label));
      tr.appendChild(el('td', 'num', o.n != null ? i(o.n) : (o.signals != null ? i(o.signals) : '—')));
      var w = (o.win_pct != null) ? o.win_pct : o[winKey || 'win'];
      tr.appendChild(el('td', 'num', w != null ? n(w, 1) + '٪' : '—'));
      tr.appendChild(el('td', 'num', o.R != null ? (o.R > 0 ? '+' : '') + n(o.R, 3) : '—'));
      tr.appendChild(el('td', 'num', o.t != null ? n(o.t, 2) : '—'));
      tb.appendChild(tr);
    }
    row('الأيام الفاضية', sa && Object.keys(sa).length ? Object.assign({}, se) : null);
    row('كل الإشارات', sa);
    row('بناء (خارج العينة)', oo.build, 'win');
    row('اختبار (خارج العينة)', oo.test, 'win');
    row('بناء — أيام فاضية', oo.build_empty, 'win');
    row('اختبار — أيام فاضية', oo.test_empty, 'win');
    t.appendChild(tb);
    box.appendChild(t);

    if (sm.benchmark_ar) {
      var bm = el('p', 'fine');
      rich(bm, sm.benchmark_ar);
      box.appendChild(bm);
    }

    if ((sm.caveats_ar || []).length) {
      box.appendChild(el('h4', 'spk-group', 'تحفّظات'));
      var ul = el('ul', 'side-cavs');
      (sm.caveats_ar || []).forEach(function (x) {
        var li = el('li');
        rich(li, x);
        ul.appendChild(li);
      });
      box.appendChild(ul);
    }

    /* المرشحين — بس لو التبويب شغال */
    if (on && (sm.candidates || []).length) {
      box.appendChild(el('h4', 'spk-group', sm.candidates_note_ar || 'مرشحي النموذج التاني'));
      /* كارت لكل سهم: كل رقم جنبه اسمه — مفيش أعمدة تتزحلق ولا تتلخبط */
      var list = el('div', 'side-cands');
      (sm.candidates || []).forEach(function (r) {
        var c = el('div', 'side-cand');
        var hd = el('div', 'side-cand-hd');
        hd.appendChild(el('b', 'tk', r.ticker || ''));
        var tgt = (r.target != null && r.close != null) ? ('هدف ' + n(r.target, 3)) : '';
        if (tgt) hd.appendChild(el('span', 'muted', tgt));
        c.appendChild(hd);
        var grid = el('div', 'side-cand-grid');
        [
          ['إغلاق', r.close == null ? '—' : n(r.close, 3)],
          ['وقف', r.stop == null ? '—' : n(r.stop, 3)],
          ['هدف', r.target == null ? '—' : n(r.target, 3)],
          ['قوة نسبية', r.rs_pp == null ? '—' : n(r.rs_pp, 2) + '٪'],
          ['عائد ٢٠ج', r.r20_pct == null ? '—' : n(r.r20_pct, 1) + '٪'],
          ['موضع الإغلاق', r.cpos_pct == null ? '—' : n(r.cpos_pct, 0) + '٪'],
          ['فوليوم', r.vol_x == null ? '—' : n(r.vol_x, 2) + '×'],
          ['تداول (م)', r.turnover_m == null ? '—' : n(r.turnover_m, 1)]
        ].forEach(function (kv) {
          var d = el('div', 'side-kv');
          d.appendChild(el('span', 'k', kv[0]));
          d.appendChild(el('b', 'v', kv[1]));
          grid.appendChild(d);
        });
        c.appendChild(grid);
        list.appendChild(c);
      });
      box.appendChild(list);
    }
  }

  /* ---------- التشغيل ---------- */
  Promise.all([getJSON('data/signal.json'), getJSON('data/history.json'), getJSON('data/live.json'), getJSON('data/review_v7.json'), getJSON('data/spike_research.json'), getJSON('data/spike_candidates.json'), getJSON('data/prebreak_candidates.json'), getJSON('data/movers_why.json'), getJSON('data/side_model.json'), getJSON('card_rows.json')])
    .then(function (r) {
      var sig = r[0] || { state: 'no_data', signals: [], watch: [], engine: {} };
      var hist = r[1], live = r[2], v7 = r[3], spike = r[4], spikec = r[5], prebreak = r[6];
      var movers = r[7];
      var side = r[8];
      window.__card_date = (r[9] && r[9].date) || null;
      V7 = v7;
      window.__live = live;
      window.__prebreak = prebreak;
      function safe(fn, arg) { try { fn(arg); } catch (e) { if (window.console) console.error(e); } }
      safe(paintStatus, sig);
      safe(function () { renderTopBar(sig, live); });
      safe(renderHero, sig);
      safe(renderClass, sig);
      safe(function () { renderRule(sig.engine && sig.engine.config); });
      safe(function () { startLivePolling(sig); });
      safe(renderProfiles, sig);
      safe(renderWatch, sig);
      safe(function () { renderEval(sig, v7); });
      safe(function () { renderReview(sig, v7); });
      safe(function () { renderHistory(hist, sig); });
      safe(renderStats, sig);
      safe(function () { renderSpike(spike); });
      safe(function () { renderSpikeCand(spikec); });
      safe(function () { renderMovers(movers); });
      safe(function () { renderSide(side); });
      safe(function () { bindCalc(sig); });
      safe(renderFoot, sig);
      safe(initLessons);
      safe(structureHeads);
      safe(initTabs);
      safe(initCollapse);
      safe(initPagers);
    });
})();
