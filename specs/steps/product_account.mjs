// Run the shipped account client against an in-memory Supabase protocol fixture.
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';

const code = readFileSync(new URL('../../templates/product/public/account/account.js',import.meta.url),'utf8');
const origin=new URL(process.argv[2] || 'https://product.invalid').origin;
const service='https://project.supabase.co';
const users=new Map(), files=new Map(), codes=new Map(), sessions=new Map();
const element = () => ({children:[],hidden:true,append(x){this.children.push(x)},replaceChildren(){this.children=[]}});
const base64url=(b)=>Buffer.from(b).toString('base64url');
const response=(code,payload)=>({ok:code>=200&&code<300,status:code,json:async()=>payload,blob:async()=>payload});
const pause=()=>new Promise(resolve=>setImmediate(resolve));

async function protocol(path,opts) {
  if(path==='/.well-known/darkroom-product.json')return response(200,{url:service,publishableKey:'sb_publishable_fixture'});
  const url=new URL(path);
  assert.equal(url.origin,service);
  assert.equal(opts.headers.apikey,'sb_publishable_fixture');
  if(url.pathname==='/auth/v1/token'){
    assert.equal(url.searchParams.get('grant_type'),'pkce');
    const req=JSON.parse(opts.body);
    const grant=codes.get(req.auth_code);
    assert(grant);
    const challenge=base64url(await webcrypto.subtle.digest('SHA-256',new TextEncoder().encode(req.code_verifier)));
    assert.equal(challenge,grant.challenge);
    codes.delete(req.auth_code);
    const user=users.get(grant.email)||{id:webcrypto.randomUUID(),email:grant.email};
    users.set(grant.email,user);
    const token=webcrypto.randomUUID();
    sessions.set(token,user);
    return response(200,{access_token:token,refresh_token:'refresh',expires_at:Date.now()/1000+60*60,user});
  }
  const bearer=opts.headers.Authorization?.split(' ')[1];const user=sessions.get(bearer);
  if(!user)return response(401,{});
  const listing='/storage/v1/object/list/user-documents';
  if(url.pathname===listing){
    const {prefix}=JSON.parse(opts.body);
    return response(200,prefix===user.id ? [...files.keys()].filter(x=>x.startsWith(prefix+'/')).map(name=>({id:name,name:name.slice(prefix.length+1)})) : []);
  }
  const upload='/storage/v1/object/user-documents/';
  const download='/storage/v1/object/authenticated/user-documents/';
  const key=decodeURIComponent(url.pathname.slice((url.pathname.startsWith(download)?download:upload).length));
  if(!key.startsWith(user.id+'/'))return response(403,{});
  if(url.pathname.startsWith(upload)) {files.set(key,opts.body);return response(201,{});}
  return response(files.has(key)?200:404,files.get(key));
}

function tab(email){
  const store=new Map();let destination;
  const sessionStorage={getItem:k=>store.get(k)||null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)};
  async function navigate(href) {
    const els=Object.fromEntries(['status','login','signed','upload','files','logout'].map(id=>[id,element()]));
    const doc={querySelector:key=>els[key.slice(1)],createElement:element};
    const context={document:doc,location:{href,origin,assign:v=>{destination=v}},sessionStorage,
      history:{replaceState(){}},URL,URLSearchParams,crypto:webcrypto,TextEncoder,Uint8Array,btoa,
      fetch:protocol,setTimeout,clearTimeout,console};
    vm.runInNewContext(code,context);
    for(let i=0;i<3000 && !els.status.textContent;i++)await pause();
    return els;
  }
  return {
    async signIn(){
      store.clear();
      const landing=await navigate(origin+'/account/');
      assert.equal(landing.login.hidden,false);
      await landing.login.onclick();
      const url=new URL(destination);
      assert.equal(url.origin,service);assert.equal(url.searchParams.get('provider'),'google');
      assert.equal(url.searchParams.get('redirect_to'),origin+'/account/');
      assert.equal(url.searchParams.get('code_challenge_method'),'s256');
      const auth=webcrypto.randomUUID();
      codes.set(auth,{email,challenge:url.searchParams.get('code_challenge')});
      const els=await navigate(origin+'/account/?code='+auth);
      assert.equal(els.signed.hidden,false);
      for(let i=0;i<6;i++)await pause();
      return {els,session:JSON.parse(store.get('product-auth-session'))};
    }
  };
}

const a=tab('synthetic-a@example.invalid');
const first=await a.signIn();
assert.equal(users.size,1);
const file={name:'fixture.txt',type:'text/plain',size:5};
first.els.upload.querySelector=()=>({files:[file]});first.els.upload.reset=()=>{};
await first.els.upload.onsubmit({preventDefault(){}});
assert.equal(files.size,1);
const returning=await a.signIn();
assert.equal(returning.session.user.id,first.session.user.id);
assert.equal(returning.els.files.children.length,1);
const second=await tab('synthetic-b@example.invalid').signIn();
assert.notEqual(first.session.user.id,second.session.user.id);
assert.equal(second.els.files.children.length,0);
const key=[...files.keys()][0];
const direct=await protocol(service+'/storage/v1/object/authenticated/user-documents/'+key,{headers:{apikey:'sb_publishable_fixture',Authorization:'Bearer '+second.session.access_token}});
assert.equal(direct.status,403);
console.log(JSON.stringify({first:true,returning:true,isolated:true,knownFileStatus:direct.status,users:users.size}));
