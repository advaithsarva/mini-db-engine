/* mini-db-engine — ZERO UI client (XSS-safe DOM construction) */
(function () {
  'use strict';

  function initTheme() {
    const html = document.documentElement;
    html.setAttribute('data-theme', localStorage.getItem('zero-theme') || 'light');
    const btn = document.getElementById('themeToggle');
    if (btn) {
      btn.addEventListener('click', () => {
        const next = html.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
        html.setAttribute('data-theme', next);
        try { localStorage.setItem('zero-theme', next); } catch (e) {}
      });
    }
  }

  function makeTag(cls, text) {
    const s = document.createElement('span');
    s.className = `tag ${cls}`;
    s.textContent = text;
    return s;
  }

  function renderState(state) {
    if (!state) return;
    document.getElementById('statTables').textContent = String((state.tables || []).length);
    document.getElementById('statPages').textContent = String(state.num_pages ?? 0);
    const pool = state.buffer_pool || { cached_pages: [], dirty_pages: [], capacity: 0 };
    document.getElementById('statPool').textContent = `Pool: ${pool.cached_pages.length}/${pool.capacity} cached · ${pool.dirty_pages.length} dirty`;
    document.getElementById('statTxn').textContent = state.active_txn != null ? `TXN #${state.active_txn}` : 'NONE';
    document.getElementById('navTxnState').textContent = state.active_txn != null ? `IN TXN #${state.active_txn}` : 'AUTOCOMMIT';
    document.getElementById('statWal').textContent = String(state.wal_count ?? 0);
    document.getElementById('poolBadge').textContent = `DIRTY PAGES: ${pool.dirty_pages.length}`;

    // B+Tree & Catalog view
    const btBox = document.getElementById('btreeContainer');
    btBox.innerHTML = '';
    if (!state.tables || !state.tables.length) {
      const msg = document.createElement('div');
      msg.className = 'mono mute';
      msg.textContent = 'No tables in catalog. Run CREATE TABLE + INSERT to inspect B+tree pages.';
      btBox.appendChild(msg);
    } else {
      state.tables.forEach(tbl => {
        const win = document.createElement('div');
        win.className = 'win';
        win.style.marginBottom = 'var(--s1)';

        const bar = document.createElement('div');
        bar.className = 'bar mono';
        bar.appendChild(document.createElement('i'));
        bar.appendChild(document.createElement('i'));
        bar.appendChild(document.createElement('i'));
        const title = document.createElement('span');
        title.textContent = `TABLE ${tbl.name} (${tbl.columns.join(', ')})`;
        bar.appendChild(title);
        const right = document.createElement('span');
        right.className = 'r';
        right.appendChild(makeTag('acc', `ROOT PAGE ${tbl.root_page}`));
        right.appendChild(makeTag('ok', `${tbl.row_count} ROWS`));
        right.appendChild(makeTag('mute', `HEIGHT ${tbl.tree_height} · ${tbl.node_count} NODES`));
        bar.appendChild(right);
        win.appendChild(bar);

        const grid = document.createElement('div');
        grid.className = 'tree-grid';
        (tbl.nodes || []).forEach(node => {
          const card = document.createElement('div');
          card.className = `tree-node ${node.is_leaf ? 'leaf' : 'internal'}`;

          const head = document.createElement('div');
          head.style.display = 'flex';
          head.style.justifyContent = 'space-between';
          head.style.marginBottom = '.45rem';
          head.appendChild(makeTag(node.is_leaf ? 'ok' : 'acc', node.is_leaf ? `LEAF · P${node.page}` : `INTERNAL · P${node.page}`));
          const depthEl = document.createElement('span');
          depthEl.className = 'mono mute';
          depthEl.textContent = `DEPTH ${node.depth}`;
          head.appendChild(depthEl);
          card.appendChild(head);

          const keysLine = document.createElement('div');
          keysLine.className = 'mono';
          keysLine.style.marginBottom = '.4rem';
          keysLine.textContent = `KEYS: [${(node.keys || []).join(', ')}]`;
          card.appendChild(keysLine);

          if (node.is_leaf) {
            (node.values_preview || []).forEach(r => {
              const rowDiv = document.createElement('div');
              rowDiv.style.fontFamily = '"Geist Mono", monospace';
              rowDiv.style.fontSize = '.72rem';
              rowDiv.style.color = 'var(--mute)';
              rowDiv.textContent = JSON.stringify(r);
              card.appendChild(rowDiv);
            });
          } else {
            const chDiv = document.createElement('div');
            chDiv.className = 'mono mute';
            chDiv.textContent = `CHILDREN PAGES: [${(node.children || []).join(', ')}]`;
            card.appendChild(chDiv);
          }
          grid.appendChild(card);
        });
        win.appendChild(grid);
        btBox.appendChild(win);
      });
    }

    // WAL Table
    const walBody = document.getElementById('walTableBody');
    walBody.innerHTML = '';
    if (!state.wal || !state.wal.length) {
      const tr = document.createElement('tr');
      const td = document.createElement('td');
      td.colSpan = 5;
      td.className = 'mono mute';
      td.textContent = 'WAL empty (clean or truncated after reopen recovery).';
      tr.appendChild(td);
      walBody.appendChild(tr);
    } else {
      state.wal.forEach(rec => {
        const tr = document.createElement('tr');
        const cls = rec.type === 'COMMIT' ? 'ok' : rec.type === 'ROLLBACK' ? 'bad' : rec.type === 'WRITE' ? 'acc' : 'mute';
        [String(rec.lsn), rec.type, String(rec.txn_id ?? '—'), String(rec.page_num ?? '—'), rec.after_b64_len ? `${rec.after_b64_len} b64 chars` : '—'].forEach((val, idx) => {
          const td = document.createElement('td');
          if (idx === 1) td.appendChild(makeTag(cls, val));
          else td.textContent = val;
          tr.appendChild(td);
        });
        walBody.appendChild(tr);
      });
    }

    // Buffer Pool View
    const bpEl = document.getElementById('bufferPoolView');
    bpEl.innerHTML = '';
    const dirtySet = new Set(pool.dirty_pages || []);
    const wrap = document.createElement('div');
    wrap.style.display = 'flex';
    wrap.style.flexWrap = 'wrap';
    wrap.style.gap = '.4rem';
    (pool.cached_pages || []).forEach(pg => {
      wrap.appendChild(makeTag(dirtySet.has(pg) ? 'amb' : 'ok', `PAGE ${pg}${dirtySet.has(pg) ? ' (DIRTY)' : ' (CLEAN)'}`));
    });
    if (!(pool.cached_pages || []).length) {
      const empty = document.createElement('span');
      empty.className = 'mono mute';
      empty.textContent = 'No pages pinned in buffer pool yet.';
      wrap.appendChild(empty);
    }
    bpEl.appendChild(wrap);
  }

  function renderSqlOutputs(data) {
    const wrap = document.getElementById('resultTableWrap');
    const term = document.getElementById('execTerminal');
    const status = document.getElementById('resultStatus');
    wrap.innerHTML = '';
    status.innerHTML = '';

    const stmts = data.statements || [];
    const last = stmts[stmts.length - 1];
    const allOk = stmts.every(s => s.ok);
    status.appendChild(makeTag(allOk ? 'ok' : 'bad', allOk ? `${stmts.length} STMT OK` : 'ERROR'));

    // Find last SELECT result with rows if available
    const lastRowsStmt = [...stmts].reverse().find(s => s.ok && Array.isArray(s.result));
    if (lastRowsStmt) {
      const rows = lastRowsStmt.result;
      if (!rows.length) {
        const empty = document.createElement('div');
        empty.className = 'mono mute';
        empty.textContent = 'Query returned 0 rows.';
        wrap.appendChild(empty);
      } else {
        const cols = Array.from(new Set(rows.flatMap(r => Object.keys(r))));
        const tbl = document.createElement('table');
        tbl.className = 'tbl';
        const thead = document.createElement('thead');
        const hr = document.createElement('tr');
        cols.forEach(c => {
          const th = document.createElement('th');
          th.textContent = c;
          hr.appendChild(th);
        });
        thead.appendChild(hr);
        tbl.appendChild(thead);
        const tbody = document.createElement('tbody');
        rows.forEach(r => {
          const tr = document.createElement('tr');
          cols.forEach(c => {
            const td = document.createElement('td');
            td.textContent = r[c] == null ? 'NULL' : String(r[c]);
            tr.appendChild(td);
          });
          tbody.appendChild(tr);
        });
        tbl.appendChild(tbody);
        wrap.appendChild(tbl);
      }
    } else if (last) {
      const div = document.createElement('div');
      div.className = last.ok ? 'mono ok' : 'mono bad';
      div.textContent = last.ok ? `RESULT: ${JSON.stringify(last.result)}` : last.error;
      wrap.appendChild(div);
    }

    const lines = stmts.map((s, i) => {
      if (s.ok) {
        return `[${i + 1}] (${s.elapsed_ms} ms) ${s.sql}\n    AST: ${JSON.stringify(s.ast)}\n    OUT: ${JSON.stringify(s.result)}`;
      }
      return `[${i + 1}] (${s.elapsed_ms} ms) ${s.sql}\n    ERR: ${s.error}`;
    });
    term.textContent = lines.join('\n\n');
  }

  async function runSql(sqlText) {
    const res = await fetch('/api/sql', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sql: sqlText })
    });
    const data = await res.json();
    if (data.error) {
      document.getElementById('execTerminal').textContent = `ERROR: ${data.error}`;
      return;
    }
    renderSqlOutputs(data);
    renderState(data.state);
  }

  async function loadSamples() {
    const res = await fetch('/api/samples');
    const data = await res.json();
    const list = document.getElementById('sampleList');
    list.innerHTML = '';
    (data.samples || []).forEach(s => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'sample-btn';
      const left = document.createElement('span');
      left.textContent = s.title;
      const right = makeTag('acc', 'SAMPLE');
      b.appendChild(left);
      b.appendChild(right);
      b.addEventListener('click', () => {
        document.getElementById('sqlInput').value = s.sql;
        runSql(s.sql);
      });
      list.appendChild(b);
    });
  }

  async function loadInitialState() {
    const res = await fetch('/api/state');
    const state = await res.json();
    renderState(state);
  }

  document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    loadInitialState();
    loadSamples();

    document.getElementById('runSqlBtn').addEventListener('click', () => {
      runSql(document.getElementById('sqlInput').value);
    });
    document.getElementById('btnBegin').addEventListener('click', () => runSql('BEGIN'));
    document.getElementById('btnCommit').addEventListener('click', () => runSql('COMMIT'));
    document.getElementById('btnRollback').addEventListener('click', () => runSql('ROLLBACK'));

    document.getElementById('resetDbBtn').addEventListener('click', async () => {
      const res = await fetch('/api/reset', { method: 'POST' });
      const data = await res.json();
      renderState(data.state);
      document.getElementById('execTerminal').textContent = '// Database reset to fresh empty catalog (page 0)';
    });

    document.getElementById('reopenNavBtn').addEventListener('click', async () => {
      const res = await fetch('/api/reopen', { method: 'POST' });
      const data = await res.json();
      renderState(data.state);
      document.getElementById('execTerminal').textContent = '// Closed & reopened Database(db_path, wal_path) — WAL redo recovery executed.';
    });

    document.getElementById('runEvalBtn').addEventListener('click', async () => {
      const res = await fetch('/api/eval', { method: 'POST' });
      const data = await res.json();
      const tbody = document.getElementById('evalTableBody');
      tbody.innerHTML = '';
      (data.cases || []).forEach((c, idx) => {
        const tr = document.createElement('tr');
        const td1 = document.createElement('td'); td1.textContent = String(idx + 1);
        const td2 = document.createElement('td'); td2.textContent = c.name;
        const td3 = document.createElement('td'); td3.appendChild(makeTag(c.ok ? 'ok' : 'bad', c.ok ? 'PASS' : 'FAIL'));
        const td4 = document.createElement('td'); td4.textContent = `${c.elapsed_ms} ms`;
        tr.append(td1, td2, td3, td4);
        tbody.appendChild(tr);
      });
    });
  });
})();
