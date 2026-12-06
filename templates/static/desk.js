/* Make your home desk (Matthew, Dec 6 2026): a reader builds their own Home Desk on the front page.
   Four sources, each with a weight: a hometown team and the teams nearest it, a conference, the top of the
   At-Large Watch, and one team of their choosing. The weights split the desk's seats and set the order.
   The reader picks the desk's color from the house palette (or their team's). Everything is saved in this
   browser (localStorage "btb-desk"); there are no accounts and nothing is sent anywhere. site/desk.json is
   only fetched once a reader has built a desk or opens the knob, so the default front page costs nothing. */
(function(){
  var desk=document.getElementById('desk');if(!desk||!window.fetch)return;
  var KEY='btb-desk',rows=desk.querySelector('.desk-rows'),h2=desk.querySelector('h2'),knob=desk.querySelector('.knob'),mk=document.getElementById('desk-make');
  var orig={rows:rows.innerHTML,title:h2.textContent},data=null,loading=null,st=null;
  var TONES=[['green','Desk green'],['brick','Brick'],['brass','Brass'],['walnut','Walnut'],['press','Pressroom blue'],['paper','Newsprint'],['team','Team colors']];
  var DEF={home:'ohio',hw:4,conf:'mac',cw:2,aw:0,one:'',ow:0,seats:6,tone:'green'};
  function load(){try{return JSON.parse(localStorage.getItem(KEY)||'null');}catch(e){return null;}}
  function save(){try{localStorage.setItem(KEY,JSON.stringify(st));}catch(e){}}
  function get(){return loading||(loading=fetch('desk.json',{cache:'no-cache'}).then(function(r){return r.json();}).then(function(j){data=j;j.by={};j.teams.forEach(function(t){j.by[t.k]=t;});return j;}));}
  function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function score(s){return esc(s).replace(/(\d+-\d+)/g,'<span class="nw">$1</span>');}
  function miles(a,b){var r=Math.PI/180,x=Math.sin((b[0]-a[0])*r/2),y=Math.sin((b[1]-a[1])*r/2),h=x*x+Math.cos(a[0]*r)*Math.cos(b[0]*r)*y*y;return 7918*Math.asin(Math.sqrt(h));}
  function live(t){return t.l||t.n;}
  function byWatch(a,b){return (a.w||999)-(b.w||999);}

  /* The four sources, each a ranked list of teams with something to show. */
  function sources(){
    var T=data.teams,by=data.by,out=[],h=by[st.home];
    if(h&&st.hw>0){var near=h.ll?T.filter(function(t){return t.k!==h.k&&t.ll;}).sort(function(a,b){return miles(h.ll,a.ll)-miles(h.ll,b.ll);}):[];
      out.push({id:'home',w:+st.hw,name:h.s,list:[h].concat(near)});}
    if(st.conf&&st.cw>0){var c=data.confs.filter(function(c){return c.k===st.conf;})[0];
      out.push({id:'conf',w:+st.cw,name:c?c.s:st.conf,list:T.filter(function(t){return t.c===st.conf;}).sort(byWatch)});}
    if(st.aw>0)out.push({id:'atl',w:+st.aw,name:'At\u2011Large',list:T.filter(function(t){return t.w;}).sort(byWatch)});
    if(st.one&&by[st.one]&&st.ow>0)out.push({id:'one',w:+st.ow,name:by[st.one].s,list:[by[st.one]],cap:1});
    out.forEach(function(s){s.list=s.list.filter(live);});
    return out.filter(function(s){return s.list.length;});
  }
  /* Seats by largest remainder of the weights, then the order: each pick's place in its own list over its weight,
     so heavier sources sit higher and the lists interleave. The hometown team itself always leads. */
  function pick(){
    var src=sources(),N=+st.seats||6,W=0,taken={},out=[];src.forEach(function(s){W+=s.w;s.n=0;s.got=[];});
    if(!W)return {rows:[],src:src};
    var q=src.map(function(s){var x=N*s.w/W;return {s:s,f:Math.floor(x),r:x-Math.floor(x)};}),left=N;
    q.forEach(function(o){o.s.quota=Math.min(o.f,o.s.cap||N);left-=o.s.quota;});
    q.slice().sort(function(a,b){return b.r-a.r||b.s.w-a.s.w;}).forEach(function(o){if(left>0&&o.s.quota<(o.s.cap||N)){o.s.quota++;left--;}});
    var order=src.slice().sort(function(a,b){return b.w-a.w;});
    function take(s){for(var i=0;i<s.list.length;i++){var t=s.list[i];if(!taken[t.k]){taken[t.k]=1;s.got.push(t);
      out.push({t:t,p:(s.id==='home'&&t.k===st.home)?-1:(s.got.length-.5)/s.w});return true;}}return false;}
    order.forEach(function(s){while(s.got.length<s.quota&&take(s));});
    var spare=N-out.length,guard=0;
    while(spare>0&&guard++<N*4){var moved=false;order.forEach(function(s){if(spare>0&&s.got.length<(s.cap||N)&&take(s)){spare--;moved=true;}});if(!moved)break;}
    out.sort(function(a,b){return a.p-b.p;});
    return {rows:out.map(function(o){return o.t;}),src:src};
  }
  function row(t){
    var l=t.l?(t.lh?'<a class="dl" href="'+esc(t.lh)+'">'+score(t.l)+'</a>':'<span class="dl">'+score(t.l)+'</span>'):'';
    var n=t.n?'<i'+(t.g?' data-gid="'+esc(t.g)+'" data-t="'+esc(t.t)+'"':'')+'>Next: '+esc(t.n)+'</i>':'';
    return '<div class="dr"><a class="dn" href="'+esc(t.h)+'">'+esc(t.s)+'</a>'+l+n+'</div>';
  }
  function paint(){
    desk.dataset.tone=st.tone||'green';
    var tc=st.tone==='team'&&data?((data.by[st.home]||data.by[st.one]||{}).col||''):'';
    if(tc){desk.style.setProperty('--tc',tc);st.tc=tc;}else{desk.style.removeProperty('--tc');delete st.tc;}
    if(!data)return;
    var p=pick(),r=p.rows,html=r.slice(0,2).map(row).join('');
    if(r.length>2)html+='<details class="desk-more"'+(matchMedia('(min-width:861px)').matches?' open':'')+'><summary>'+(r.length-2)+' more team'+(r.length===3?'':'s')+'</summary>'+r.slice(2).map(row).join('')+'</details>';
    if(!r.length)html='<p class="mk-none">Nothing on this desk yet. Give a source some weight below.</p>';
    rows.innerHTML=html;
    var names=p.src.slice().sort(function(a,b){return b.w-a.w;}).map(function(s){return s.name;}).filter(function(n,i,a){return a.indexOf(n)===i;});
    h2.textContent=names.slice(0,2).join(' · ')||'My desk';
    p.src.forEach(function(s){var o=mk.querySelector('output[data-for="'+s.id+'"]');if(o)o.textContent=s.got.length+' seat'+(s.got.length===1?'':'s');});
    ['home','conf','atl','one'].forEach(function(id){if(!p.src.some(function(s){return s.id===id;})){var o=mk.querySelector('output[data-for="'+id+'"]');if(o)o.textContent='Off';}});
    if(window.btbLive)window.btbLive(rows);
    document.documentElement.classList.remove('my-desk');
  }
  function teamOpts(sel,none){
    var g={},h=none?'<option value="">None</option>':'';
    data.teams.forEach(function(t){(g[t.cs]=g[t.cs]||[]).push(t);});
    data.confs.forEach(function(c){var ts=(g[c.s]||[]).slice().sort(function(a,b){return a.s.localeCompare(b.s);});if(!ts.length)return;
      h+='<optgroup label="'+esc(c.s)+'">'+ts.map(function(t){return '<option value="'+esc(t.k)+'"'+(t.k===sel?' selected':'')+'>'+esc(t.s)+'</option>';}).join('')+'</optgroup>';});
    return h;
  }
  function slider(k,id,label){return '<input type="range" min="0" max="5" step="1" value="'+(+st[k]||0)+'" data-k="'+k+'" aria-label="'+label+' weight"><output data-for="'+id+'"></output>';}
  function build(){
    var confs=data.confs.map(function(c){return '<option value="'+esc(c.k)+'"'+(c.k===st.conf?' selected':'')+'>'+esc(c.s)+'</option>';}).join('');
    mk.innerHTML='<p class="mk-h">Make your home desk</p>'+
      '<div class="mk-r"><label><b>Hometown</b><select data-k="home">'+teamOpts(st.home)+'</select><small>Your team, then its neighbors</small></label>'+slider('hw','home','Hometown')+'</div>'+
      '<div class="mk-r"><label><b>Conference</b><select data-k="conf">'+confs+'</select></label>'+slider('cw','conf','Conference')+'</div>'+
      '<div class="mk-r"><label><b>At-Large Watch</b><small>The top of the board</small></label>'+slider('aw','atl','At-Large Watch')+'</div>'+
      '<div class="mk-r"><label><b>One team</b><select data-k="one">'+teamOpts(st.one,true)+'</select></label>'+slider('ow','one','One team')+'</div>'+
      '<div class="mk-r mk-seats" role="radiogroup" aria-label="Seats"><b>Seats</b>'+[4,6,8].map(function(n){return '<button type="button" data-seats="'+n+'" aria-pressed="'+(+st.seats===n)+'">'+n+'</button>';}).join('')+'</div>'+
      '<div class="mk-r mk-tones" role="radiogroup" aria-label="Desk color"><b>Color</b>'+TONES.map(function(t){return '<button type="button" class="sw sw-'+t[0]+'" data-tone="'+t[0]+'" title="'+t[1]+'" aria-label="'+t[1]+'" aria-pressed="'+(st.tone===t[0])+'"></button>';}).join('')+'</div>'+
      '<div class="mk-act"><button type="button" class="mk-done">Done</button><button type="button" class="mk-reset">Back to our desk</button></div>'+
      '<p class="mk-note">Weights split the seats and set the order. Saved in this browser only. No account, nothing sent.</p>';
  }
  function toggle(on){mk.hidden=!on;knob.setAttribute('aria-expanded',on);knob.textContent=on?'Close':'Make your home desk';desk.classList.toggle('making',on);}
  knob.addEventListener('click',function(){
    if(!mk.hidden){toggle(false);return;}
    knob.textContent='Loading…';
    get().then(function(){if(!st){st=Object.assign({},DEF);save();}if(!mk.firstChild)build();toggle(true);paint();})
      .catch(function(){knob.textContent='Make your home desk';});
  });
  mk.addEventListener('input',function(e){if(!st)return;var k=e.target.dataset.k;if(!k)return;st[k]=e.target.type==='range'?+e.target.value:e.target.value;
      if(k==='one'&&st.one&&!st.ow){st.ow=2;mk.querySelector('[data-k="ow"]').value=2;}
      if(k==='home'&&!st.hw){st.hw=3;mk.querySelector('[data-k="hw"]').value=3;}
      if(k==='conf'&&!st.cw){st.cw=2;mk.querySelector('[data-k="cw"]').value=2;}
      save();paint();});
    mk.addEventListener('click',function(e){if(!st)return;var b=e.target.closest('button');if(!b)return;
      if(b.dataset.seats){st.seats=+b.dataset.seats;[].forEach.call(mk.querySelectorAll('[data-seats]'),function(x){x.setAttribute('aria-pressed',x===b);});save();paint();}
      else if(b.dataset.tone){st.tone=b.dataset.tone;[].forEach.call(mk.querySelectorAll('[data-tone]'),function(x){x.setAttribute('aria-pressed',x===b);});save();paint();}
      else if(b.classList.contains('mk-done'))toggle(false);
      else if(b.classList.contains('mk-reset')){try{localStorage.removeItem(KEY);}catch(x){}st=null;mk.innerHTML='';rows.innerHTML=orig.rows;h2.textContent=orig.title;
        delete desk.dataset.tone;desk.style.removeProperty('--tc');toggle(false);if(window.btbLive)window.btbLive(rows);}});
  var saved=load();
  if(saved){st=Object.assign({},DEF,saved);get().then(paint).catch(function(){document.documentElement.classList.remove('my-desk');});}
  setTimeout(function(){document.documentElement.classList.remove('my-desk');},2500);
})();
