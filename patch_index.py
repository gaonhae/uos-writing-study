# Injects login overlay + server sync into the existing index.html (original untouched).
import re, sys
src = open('/Users/gaonhae/dev/betterStudy/index.html', encoding='utf-8').read()
api = sys.argv[1] if len(sys.argv) > 1 else 'https://REPLACE.supabase.co/functions/v1/api'
js = r"""
<script>
(() => {
  const API = '%s', KEY = 'woori_writing_final_v1', CK = 'bs_session';
  const getCk = () => (document.cookie.match(new RegExp('(?:^|; )'+CK+'=([^;]*)'))||[])[1];
  const setCk = v => document.cookie = CK+'='+v+'; max-age='+30*86400+'; path=/; SameSite=Lax; Secure';
  const post = (op, b) => fetch(API+'/'+op, {method:'POST', headers:{'content-type':'application/json'}, body:JSON.stringify(b)}).then(r=>r.json().then(j=>({ok:r.ok, j})));
  let timer; const origSet = Storage.prototype.setItem;
  Storage.prototype.setItem = function(k, v) {
    origSet.call(this, k, v);
    if (k !== KEY || !getCk()) return;
    clearTimeout(timer);
    timer = setTimeout(() => post('save', {token:getCk(), state:JSON.parse(v)}), 1500);
  };
  function overlay() {
    const d = document.createElement('div');
    d.style.cssText = 'position:fixed;inset:0;z-index:99999;background:#fff;display:flex;align-items:center;justify-content:center;font-family:sans-serif';
    d.innerHTML = '<form style="width:300px;display:grid;gap:10px"><h2>학습 기록 불러오기</h2><input id="bsn" placeholder="별명" maxlength="20" required style="padding:12px"><input id="bsp" placeholder="전화번호 뒤 4자리" inputmode="numeric" maxlength="4" pattern="\\d{4}" required style="padding:12px"><button style="padding:12px">시작</button><p id="bse" style="color:#c00;margin:0"></p><small>처음이면 자동으로 새 기록이 만들어져요. 같은 별명+숫자로 다른 기기에서도 이어서 풀 수 있어요.</small></form>';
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
  addEventListener('DOMContentLoaded', () => { if (!getCk()) overlay(); });
})();
</script>
""" % api
# hook must run before the app reads storage: put in <head>
out = src.replace('<head>', '<head>' + js, 1)
assert out != src
open('index.html', 'w', encoding='utf-8').write(out)
print('ok', len(out))
