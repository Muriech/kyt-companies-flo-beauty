(function(){
  var fab=document.getElementById('ai-fab'),box=document.getElementById('ai-box');
  if(!fab)return;
  var log=document.getElementById('ai-log'),form=document.getElementById('ai-form'),input=document.getElementById('ai-input'),hist=[];
  function csrf(){var m=document.cookie.match(/csrftoken=([^;]+)/);return m?m[1]:''}
  function add(cls,t){var d=document.createElement('div');d.className='ai-msg '+cls;d.textContent=t;log.appendChild(d);log.scrollTop=log.scrollHeight;return d}
  fab.addEventListener('click',function(){box.style.display=box.style.display==='block'?'none':'block';if(box.style.display==='block'&&!log.children.length)add('ai-bot','Hi! Ask me about products, delivery, or your order.')});
  form.addEventListener('submit',function(e){
    e.preventDefault();var q=input.value.trim();if(!q)return;input.value='';add('ai-user',q);var wait=add('ai-bot','…');
    fetch(form.dataset.url,{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':csrf()},credentials:'same-origin',body:JSON.stringify({message:q,history:hist})})
      .then(function(r){return r.json()}).then(function(d){wait.textContent=d.reply||d.error||'Sorry, something went wrong.';if(d.reply){hist.push({role:'user',content:q},{role:'assistant',content:d.reply})}})
      .catch(function(){wait.textContent='Could not reach the assistant.'});
  });
})();
