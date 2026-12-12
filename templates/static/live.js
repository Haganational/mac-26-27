/* Live scores (Matthew, Dec 4 2026): while a game on this page is being played, the reader's browser asks ESPN's public
   scoreboard for the current score about once a minute and updates the ribbon and the Home Desk in place. No back end;
   if the feed fails the page simply keeps the scores it was built with. Stops when every game is final or the tab is hidden. */
(function(){
  var els=[].slice.call(document.querySelectorAll('[data-gid][data-t]')).filter(function(e){return e.dataset.gid&&e.dataset.t&&!e.classList.contains('is-final');});
  if(!els.length||!window.fetch)return;
  var API='https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?groups=50&limit=500&dates=';
  var fmt=new Intl.DateTimeFormat('en-CA',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit'});
  function day(t){return fmt.format(new Date(t)).replace(/-/g,'');}
  function open(){var now=Date.now();return els.filter(function(e){return !e._done&&Date.parse(e.dataset.t)<=now+6e5&&Date.parse(e.dataset.t)>now-18e6;});}
  function put(e,ev){var c=ev.competitions[0],st=ev.status.type,H,A;c.competitors.forEach(function(x){if(x.homeAway==='home')H=x;else A=x;});
    if(!H||!A||st.state==='pre')return; var fin=st.state==='post',det=fin?(st.shortDetail||'Final'):(st.shortDetail||'Live');
    if(e.classList.contains('scorehead')){  /* a game page built before the tip: the score leads, the prediction steps back */
      var bs=e.querySelectorAll('.big'),ss=e.querySelectorAll('.sub');if(bs.length<2)return;
      e.classList.remove('proj');e.removeAttribute('data-stamp');
      [A,H].forEach(function(t,i){var b=bs[i],pj=b.dataset.proj;b.textContent=t.score;b.classList.toggle('live',!fin);b.title=(fin?'Final':'Live')+' score'+(pj?' · model projected '+pj:'');
        if(ss[i]&&pj)ss[i].textContent=(ss[i].dataset.side||'')+' · model had '+pj;});
      var gm=document.querySelector('.gmeta'),gs=gm&&(gm.querySelector('.gstate')||gm.querySelector('.livescore small'));
      if(gs)gs.textContent=gs.classList.contains('gstate')?det+' · ':det;
      var lt=gm&&gm.querySelector('.livetag');if(lt&&fin)lt.remove();
      var st0=document.getElementById('gamer');if(st0&&!document.getElementById('pregame-k')){var k=document.createElement('p');k.id='pregame-k';k.className='pregame-k';
        k.textContent='Pregame preview, written before the tip.'+(fin?' The recap and box score post here shortly.':'');st0.insertBefore(k,st0.firstChild);}
      var mh=document.querySelector('#model h2');if(mh)mh.textContent="Before tip: the model's call";
      if(fin)e._done=1;return;}
    if(e.classList.contains('mq-row')){  /* the marquee's letter board: changed letters flip into place, no ticker */
      var w=+A.score>=+H.score?[e.dataset.a,A.score,e.dataset.h,H.score]:[e.dataset.h,H.score,e.dataset.a,A.score];
      mqSet(e,fin?'Final':'Live',w[0]+' '+w[1]+', '+w[2]+' '+w[3],!fin);if(fin)e._done=1;return;}
  if(e.tagName==='A'){var sp=e.querySelectorAll('span');if(sp.length<2)return;
      e.classList.toggle('is-live',!fin);e.classList.toggle('is-final',fin);
      e.querySelector('i').textContent=(e.dataset.lg?e.dataset.lg+' · ':'')+det;
      [[sp[0],A,H],[sp[1],H,A]].forEach(function(r){var b=r[0].querySelector('b');if(!b){b=document.createElement('b');r[0].appendChild(b);}b.textContent=r[1].score;
        r[0].classList.toggle('lose',fin&&+r[1].score<+r[2].score);});
    }else{e.textContent=(fin?'Final: ':'Live: ')+A.team.shortDisplayName+' '+A.score+', '+H.team.shortDisplayName+' '+H.score+(fin?'':' · '+det);e.classList.toggle('live-now',!fin);}
    if(fin)e._done=1;}
  function mqSet(e,lead,text,live){var l=e.querySelector('.mq-l'),t=e.querySelector('.mq-t');if(!l||!t)return;
    var old=t.dataset.v||t.textContent;l.textContent=lead;e.classList.toggle('live',live);if(old===text&&t.dataset.v)return;
    t.dataset.v=text;t.textContent='';var n=0;
    text.split('').forEach(function(c,i){var s=document.createElement('i');s.textContent=c;if(c!==old.charAt(i)){s.className='flip';s.style.animationDelay=(n++*45)+'ms';}t.appendChild(s);});
    t.setAttribute('aria-label',text);}
  function tick(){var o=open();
    if(!o.length){var nx=els.filter(function(e){return !e._done&&Date.parse(e.dataset.t)>Date.now();}).map(function(e){return Date.parse(e.dataset.t);}).sort()[0];
      if(nx)setTimeout(tick,Math.min(nx-Date.now()-3e5,36e5)>0?Math.min(nx-Date.now()-3e5,36e5):6e4);return;}
    if(document.hidden){setTimeout(tick,6e4);return;}
    var days={};o.forEach(function(e){days[day(e.dataset.t)]=1;});
    Promise.all(Object.keys(days).map(function(d){return fetch(API+d).then(function(r){return r.json();});})).then(function(rs){
      var by={};rs.forEach(function(j){(j.events||[]).forEach(function(ev){by[ev.id]=ev;});});
      els.forEach(function(e){var ev=by[e.dataset.gid];if(ev&&!e._done)try{put(e,ev);}catch(x){}});
    }).catch(function(){}).then(function(){setTimeout(tick,6e4);});}
  tick();
})();
