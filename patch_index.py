# Injects login overlay + server sync into the existing index.html (original untouched).
import re, sys
src = open('/Users/gaonhae/dev/betterStudy/index.html', encoding='utf-8').read()
api = sys.argv[1] if len(sys.argv) > 1 else 'https://REPLACE.supabase.co/functions/v1/api'
js = r"""
<style>
.bs-overlay {
  position: fixed;
  inset: 0;
  z-index: 99999;
  background: var(--bg);
  color: var(--text);
  font-family: var(--font-sans);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px 16px;
  overflow-y: auto;
}
.bs-card {
  width: 100%%;
  max-width: 400px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 24px 20px;
}
.bs-head {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}
.bs-title {
  margin: 0;
  font-size: 22px;
  font-weight: 800;
  letter-spacing: -0.02em;
  color: var(--text);
}
.bs-fields {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.bs-label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 14px;
  font-weight: 700;
  color: var(--text);
}
.bs-input {
  min-height: 48px;
  font-size: 16px;
}
.bs-err {
  margin: 0;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  background: var(--err-soft);
  color: var(--err);
  font-size: 14px;
  font-weight: 700;
  line-height: 1.45;
}
.bs-err:empty {
  display: none;
}
.bs-notice {
  background: var(--brand-soft);
  border-left: 3px solid var(--brand);
  border-radius: var(--radius-md);
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-size: 14px;
  line-height: 1.55;
  color: var(--text);
}
.bs-notice-warn {
  font-weight: 700;
  color: var(--brand);
}
</style>
<script>
(() => {
  const API = '%s', KEY = 'woori_writing_final_v1', CK = 'bs_session';
  const getCk = () => (document.cookie.match(new RegExp('(?:^|; )'+CK+'=([^;]*)'))||[])[1];
  const setCk = v => document.cookie = CK+'='+v+'; max-age='+30*86400+'; path=/; SameSite=Lax; Secure';
  const post = (op, b) => fetch(API+'/'+op, {method:'POST', headers:{'content-type':'application/json'}, body:JSON.stringify(b)}).then(r=>r.json().then(j=>({ok:r.ok, j})));
  const setBadge = (t, c) => { const el = document.getElementById('syncBadge'); if (el) { el.textContent = t; el.className = 'badge ' + c; } };
  const origFetch = window.fetch.bind(window);
  window.fetch = function(u, o) {
    if (typeof u === 'string' && u.startsWith('/api/state')) {
      return Promise.resolve(new Response('{}', {status:200, headers:{'content-type':'application/json'}}));
    }
    return origFetch(u, o);
  };
  let timer; const origSet = Storage.prototype.setItem;
  Storage.prototype.setItem = function(k, v) {
    origSet.call(this, k, v);
    if (k !== KEY || !getCk()) return;
    setBadge('저장 중...', 'badge-sub');
    clearTimeout(timer);
    timer = setTimeout(() => post('save', {token:getCk(), state:JSON.parse(v)})
      .then(({ok}) => setBadge(ok ? '클라우드 저장됨' : '저장 실패', ok ? 'badge-ok' : 'badge-err'))
      .catch(() => setBadge('오프라인', 'badge-err')), 1500);
  };
  function overlay() {
    const d = document.createElement('div');
    d.className = 'bs-overlay';
    d.innerHTML = [
      '<form class="card bs-card">',
      '<div class="bs-head">',
      '<span class="badge badge-brand">대학글쓰기 기말 대비</span>',
      '<h2 class="bs-title">학습 기록 불러오기</h2>',
      '</div>',
      '<div class="bs-fields">',
      '<label class="bs-label">아이디',
      '<input id="bsn" class="search-input bs-input" placeholder="사용할 아이디를 입력해 주세요" maxlength="20" autocomplete="username" required>',
      '</label>',
      '<label class="bs-label">전화번호 뒤 4자리',
      '<input id="bsp" class="search-input bs-input" placeholder="숫자 4자리" inputmode="numeric" maxlength="4" pattern="\\d{4}" required>',
      '</label>',
      '</div>',
      '<p id="bse" class="bs-err" role="alert"></p>',
      '<button type="submit" class="btn btn-primary">학습 시작하기</button>',
      '<div class="bs-notice">',
      '<div>여기서 입력한 아이디와 전화번호 뒤 4자리로 다른 기기(폰·태블릿·PC)에서 로그인하면 풀이 기록과 오답 노트가 그대로 이어져요.</div>',
      '<div>처음이면 자동으로 새 기록이 만들어지고, 이미 사용 중인 아이디는 숫자가 맞아야 열려요.</div>',
      '<div class="bs-notice-warn">아이디와 숫자 4자리를 꼭 기억해 두세요. 잊으면 기록을 되찾을 수 없어요.</div>',
      '</div>',
      '</form>'
    ].join('');
    document.body.appendChild(d);
    d.querySelector('form').onsubmit = async e => {
      e.preventDefault();
      const {ok, j} = await post('login', {nickname:d.querySelector('#bsn').value, pin:d.querySelector('#bsp').value});
      if (!ok) { d.querySelector('#bse').textContent = {wrong_pin:'숫자가 달라요', locked:'10분 뒤 다시 시도해 주세요'}[j.error] || '오류가 났어요'; return; }
      setCk(j.token);
      origSet.call(localStorage, KEY, j.state ? JSON.stringify(j.state) : (localStorage.getItem(KEY) || '{}'));
      location.reload();
    };
  }
  window.bsLogout = async () => { await post('logout', {token:getCk()}); localStorage.removeItem(KEY); document.cookie = CK+'=; max-age=0; path=/'; location.reload(); };
  addEventListener('DOMContentLoaded', () => { if (!getCk()) overlay(); else setTimeout(() => setBadge('클라우드 연결됨', 'badge-ok'), 50); });
})();
</script>
""" % api
# hook must run before the app reads storage: put in <head>
out = src.replace('<head>', '<head>' + js, 1)
assert out != src
open('index.html', 'w', encoding='utf-8').write(out)
print('ok', len(out))
