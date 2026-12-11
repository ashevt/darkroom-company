const status = document.querySelector('#status');
const login = document.querySelector('#login');
const signed = document.querySelector('#signed');
const upload = document.querySelector('#upload');
const list = document.querySelector('#files');
let config;
let session;
const callback = location.origin + '/account/';
const key = 'product-auth-session';
const verifierKey = 'product-auth-verifier';
const toBase64Url = (bytes) => btoa(String.fromCharCode(...bytes)).replaceAll('+','-').replaceAll('/','_').replace(/=+$/, '');
const show = (message) => { status.textContent = message; };

async function api(path, options = {}) {
  const response = await fetch(config.url + path, {...options, headers: {
    apikey: config.publishableKey,
    ...(session?.access_token ? {Authorization:'Bearer ' + session.access_token} : {}),
    ...options.headers
  }});
  if (!response.ok) throw new Error('Request failed (' + response.status + ').');
  return response;
}
function save(value) {
  session = value;
  if (value) sessionStorage.setItem(key, JSON.stringify(value));
  else sessionStorage.removeItem(key);
}
async function token(grant, payload) {
  const res = await api('/auth/v1/token?grant_type='+grant, {
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)
  });
  const value = await res.json();
  if (!value.user?.id || !value.access_token) throw new Error('The sign-in response was incomplete.');
  save(value);
}
login.onclick = async () => {
  try {
    const verifier = toBase64Url(crypto.getRandomValues(new Uint8Array(48)));
    const challenge = toBase64Url(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(verifier))));
    sessionStorage.setItem(verifierKey,verifier);
    const url = new URL(config.url+'/auth/v1/authorize');
    url.search = new URLSearchParams({provider:'google',redirect_to:callback,code_challenge:challenge,code_challenge_method:'s256'});
    location.assign(url.href);
  } catch { show('Unable to start Google sign-in.'); }
};
async function files() {
  const prefix = session.user.id;
  const response = await api('/storage/v1/object/list/user-documents', {
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prefix,limit:100,sortBy:{column:'created_at',order:'desc'}})
  });
  list.replaceChildren();
  for (const file of await response.json()) {
    if (!file.id) continue;
    const li = document.createElement('li');
    const button = document.createElement('button');
    button.textContent = file.name;
    button.onclick = async () => {
      try {
        const download = await api('/storage/v1/object/authenticated/user-documents/'+encodeURIComponent(prefix)+'/'+encodeURIComponent(file.name));
        const link = document.createElement('a');
        const url = URL.createObjectURL(await download.blob());
        link.href = url; link.download = file.name; link.click();
        setTimeout(()=>URL.revokeObjectURL(url),1000);
      } catch { show('Could not download that file.'); }
    };
    li.append(button);list.append(li);
  }
}
upload.onsubmit = async (event) => {
  event.preventDefault();
  const file = upload.querySelector('input').files[0];
  if (!file || file.size > 5 * 1024 * 1024) { show('Choose a file up to 5 MB.'); return; }
  const name = crypto.randomUUID() + '-' + file.name.replace(/[^a-z0-9_.-]/gi,'_').slice(-100);
  try {
    await api('/storage/v1/object/user-documents/'+encodeURIComponent(session.user.id)+'/'+encodeURIComponent(name),
       {method:'POST',headers:{'Content-Type':file.type || 'application/octet-stream'},body:file});
    upload.reset();await files();show('File saved.');
  } catch { show('Upload failed. Verify your session and the storage policy.'); }
};
document.querySelector('#logout').onclick = async () => {
  try { await api('/auth/v1/logout?scope=local',{method:'POST'}); }
  finally { save(null);sessionStorage.removeItem(verifierKey);location.replace(callback); }
};
async function start() {
  config = await (await fetch('/.well-known/darkroom-product.json',{cache:'no-store'})).json();
  if (!config.url || !config.publishableKey) throw new Error('Product sign-in has not been configured.');
  session = JSON.parse(sessionStorage.getItem(key) || 'null');
  const params = new URL(location.href).searchParams;
  if (params.has('code')) {
    const verifier = sessionStorage.getItem(verifierKey);
    history.replaceState(null,'',callback);
    if (!verifier) throw new Error('Sign in again in this browser tab.');
    await token('pkce',{auth_code:params.get('code'),code_verifier:verifier});
    sessionStorage.removeItem(verifierKey);
  } else if (session?.expires_at && session.expires_at < Date.now()/1000 + 60) {
    try { await token('refresh_token',{refresh_token:session.refresh_token}); } catch { save(null); }
  }
  if (!session?.access_token) { login.hidden=false;show('Sign in to access your files.'); return; }
  signed.hidden=false;show('Signed in as '+session.user.email+'.');
  try { await files(); } catch { show('Signed in. Your files could not be loaded.'); }
}
start().catch(() => { login.hidden=!config?.url;show('Could not complete sign-in. Check that this preview is an allowed return URL.'); });
